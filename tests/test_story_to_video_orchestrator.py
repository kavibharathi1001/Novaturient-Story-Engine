from types import SimpleNamespace

from app.orchestrator.story_to_video_orchestrator import (
    StoryToVideoOrchestrator,
)
from app.schemas.source_request import SourceRequest
from app.schemas.story import CanonicalStory, StoryMetadata
from app.schemas.source import SourceInfo
from app.schemas.rights import RightsInfo
from app.schemas.story import LearningInfo


class FakeSourcePipeline:
    def __init__(self, story):
        self.story = story
        self.calls = 0

    def process(self, request):
        self.calls += 1
        return SimpleNamespace(
            success=True,
            story=self.story,
            stage="completed",
            errors=[],
        )


class FakeProductionPipeline:
    def __init__(self, production):
        self.production = production
        self.calls = 0

    def process(self, story):
        self.calls += 1
        return SimpleNamespace(
            success=True,
            production=self.production,
            stage="completed",
            errors=[],
        )


class FakeVideoPipeline:
    def __init__(self):
        self.calls = 0

    def process(self, story, production):
        self.calls += 1
        return SimpleNamespace(
            success=True,
            audio_manifest=None,
            video_manifest=None,
            errors=[],
        )


def build_story():
    return CanonicalStory(
        metadata=StoryMetadata(
            story_id="story_checkpoint_test",
            title="Test Story",
            tamil_title="சோதனைக் கதை",
            language="ta",
            age_group="6-8",
            category="original",
            tags=[],
            estimated_duration_minutes=1,
        ),
        source=SourceInfo(
            source_id="src_checkpoint_test",
            source_type="original",
            url=None,
            title="Test Story",
            author=None,
            publisher=None,
            language="ta",
            fetched_at=None,
            content_hash="test-content-hash",
        ),
        rights=RightsInfo(
            status="ALLOWED",
            reason="Original test story",
            license_name=None,
            attribution_required=False,
            attribution_text=None,
            human_review_required=False,
        ),
        characters=[],
        scenes=[],
        learning=LearningInfo(
            moral=None,
            values=[],
            vocabulary=[],
            quiz=[],
        ),
        content_warnings=[],
        created_by="test",
        schema_version="1.0",
    )


class FakeProduction:
    production_id = "production_story_checkpoint_test"


def test_orchestrator_without_checkpoint_service_remains_compatible():
    source = FakeSourcePipeline(build_story())
    production = FakeProductionPipeline(FakeProduction())
    video = FakeVideoPipeline()

    orchestrator = StoryToVideoOrchestrator(
        source_pipeline=source,
        production_pipeline=production,
        media_production_pipeline=object(),
        story_video_pipeline=video,
    )

    request = SourceRequest(
        source_type="original",
        text="Original test story",
        rights_confirmed=True,
    )

    result = orchestrator.process(request)

    assert result.success is True
    assert result.stage == "completed"
    assert source.calls == 1
    assert production.calls == 1
    assert video.calls == 1

# ============================================================
# CHECKPOINT RECOVERY TESTS
# ============================================================

def build_checkpoint_production():
    from app.schemas.production_story import ProductionStory

    return ProductionStory(
        production_id="production_story_checkpoint_test",
        title="Checkpoint Test",
        tamil_title="சோதனைக் கதை",
        target_duration_minutes=1,
        language="ta",
        characters=[],
        scenes=[],
        global_visual_style="2D cartoon",
        narration_style="Tamil narration",
        music_style="Gentle music",
    )


def build_checkpoint_request(text="Original test story"):
    return SourceRequest(
        source_type="original",
        text=text,
        rights_confirmed=True,
    )


class ToggleVideoPipeline:
    def __init__(self, success=True):
        self.success = success
        self.calls = 0

    def process(self, story, production):
        self.calls += 1

        return SimpleNamespace(
            success=self.success,
            audio_manifest=None,
            video_manifest=None,
            errors=[] if self.success else ["Simulated video failure"],
        )


def build_checkpoint_orchestrator(tmp_path, video=None):
    from app.services.checkpoint_service import CheckpointService

    source = FakeSourcePipeline(build_story())
    production = FakeProductionPipeline(
        build_checkpoint_production()
    )
    video = video or FakeVideoPipeline()

    orchestrator = StoryToVideoOrchestrator(
        source_pipeline=source,
        production_pipeline=production,
        media_production_pipeline=object(),
        story_video_pipeline=video,
        checkpoint_service=CheckpointService(tmp_path),
    )

    return orchestrator, source, production, video


def test_second_run_restores_source_and_screenplay(tmp_path):
    orchestrator, source, production, video = (
        build_checkpoint_orchestrator(tmp_path)
    )

    request = build_checkpoint_request()

    first = orchestrator.process(request)
    second = orchestrator.process(request)

    assert first.success is True
    assert second.success is True

    assert source.calls == 1
    assert production.calls == 1
    assert video.calls == 2


def test_changed_original_text_generates_fresh_checkpoints(tmp_path):
    orchestrator, source, production, video = (
        build_checkpoint_orchestrator(tmp_path)
    )

    first = orchestrator.process(
        build_checkpoint_request("Original story")
    )

    second = orchestrator.process(
        build_checkpoint_request("Changed story")
    )

    assert first.success is True
    assert second.success is True

    assert source.calls == 2
    assert production.calls == 2


def test_url_source_is_fetched_again(tmp_path):
    from app.schemas.source_request import SourceRequest

    orchestrator, source, production, video = (
        build_checkpoint_orchestrator(tmp_path)
    )

    request = SourceRequest(
        source_type="url",
        url="https://example.com/story",
        rights_confirmed=True,
    )

    first = orchestrator.process(request)
    second = orchestrator.process(request)

    assert first.success is True
    assert second.success is True

    # URL source is never restored from source.json.
    assert source.calls == 2

    # Same source content and request can reuse screenplay.
    assert production.calls == 1


def test_video_failure_preserves_source_and_screenplay(tmp_path):
    video = ToggleVideoPipeline(success=False)

    orchestrator, source, production, video = (
        build_checkpoint_orchestrator(tmp_path, video)
    )

    request = build_checkpoint_request()

    first = orchestrator.process(request)

    assert first.success is False
    assert first.stage == "video"

    video.success = True

    second = orchestrator.process(request)

    assert second.success is True

    assert source.calls == 1
    assert production.calls == 1
    assert video.calls == 2


def test_corrupted_source_checkpoint_regenerates_source(tmp_path):
    from app.services.checkpoint_service import CheckpointService

    service = CheckpointService(tmp_path)

    request = build_checkpoint_request()

    fingerprint = service.fingerprint_request(request)

    checkpoint_id = f"source_{fingerprint[:24]}"

    checkpoint_path = (
        tmp_path / checkpoint_id / "source.json"
    )

    orchestrator, source, production, video = (
        build_checkpoint_orchestrator(tmp_path)
    )

    first = orchestrator.process(request)

    assert first.success is True
    assert checkpoint_path.is_file()

    checkpoint_path.write_text(
        "{corrupted json",
        encoding="utf-8",
    )

    second = orchestrator.process(request)

    assert second.success is True
    assert source.calls == 2

    # Existing screenplay remains valid for the regenerated
    # canonical story with the same identity and content.
    assert production.calls == 1

