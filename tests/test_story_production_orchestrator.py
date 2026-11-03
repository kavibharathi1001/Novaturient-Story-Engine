from types import SimpleNamespace

from app.orchestrator.story_production_orchestrator import (
    StoryProductionOrchestrator,
    StoryProductionResult,
)


class FakeProductionPipeline:
    def __init__(self, success=True):
        self.success = success

    def process(self, story):
        if not self.success:
            return SimpleNamespace(
                success=False,
                production=None,
                stage="production_validation",
                errors=["TOO_FEW_SCENES: Not enough scenes."],
            )

        return SimpleNamespace(
            success=True,
            production="VALIDATED_PRODUCTION",
            stage="completed",
            errors=[],
        )


class FakeMediaProductionPipeline:
    def __init__(self, success=True):
        self.success = success
        self.received_story = None
        self.received_production = None

    def process(self, story, production):
        self.received_story = story
        self.received_production = production

        if not self.success:
            return SimpleNamespace(
                success=False,
                manifest=None,
                stage="media_generation",
                errors=["Image generation failed."],
            )

        return SimpleNamespace(
            success=True,
            manifest="ASSET_MANIFEST",
            stage="completed",
            errors=[],
        )


def test_orchestrator_success():
    story = object()

    production_pipeline = FakeProductionPipeline(success=True)
    media_pipeline = FakeMediaProductionPipeline(success=True)

    orchestrator = StoryProductionOrchestrator(
        production_pipeline=production_pipeline,
        media_production_pipeline=media_pipeline,
    )

    result = orchestrator.process(story)

    assert isinstance(result, StoryProductionResult)
    assert result.success is True
    assert result.stage == "completed"

    assert result.production == "VALIDATED_PRODUCTION"
    assert result.manifest == "ASSET_MANIFEST"
    assert result.errors == []

    assert media_pipeline.received_story is story
    assert media_pipeline.received_production == "VALIDATED_PRODUCTION"


def test_orchestrator_stops_when_production_fails():
    story = object()

    production_pipeline = FakeProductionPipeline(success=False)
    media_pipeline = FakeMediaProductionPipeline(success=True)

    orchestrator = StoryProductionOrchestrator(
        production_pipeline=production_pipeline,
        media_production_pipeline=media_pipeline,
    )

    result = orchestrator.process(story)

    assert result.success is False
    assert result.stage == "production_validation"

    assert result.production is None
    assert result.manifest is None
    assert result.errors == [
        "TOO_FEW_SCENES: Not enough scenes."
    ]

    assert media_pipeline.received_story is None
    assert media_pipeline.received_production is None


def test_orchestrator_stops_when_media_fails():
    story = object()

    production_pipeline = FakeProductionPipeline(success=True)
    media_pipeline = FakeMediaProductionPipeline(success=False)

    orchestrator = StoryProductionOrchestrator(
        production_pipeline=production_pipeline,
        media_production_pipeline=media_pipeline,
    )

    result = orchestrator.process(story)

    assert result.success is False
    assert result.stage == "media_generation"

    assert result.production == "VALIDATED_PRODUCTION"
    assert result.manifest is None
    assert result.errors == [
        "Image generation failed."
    ]


def test_orchestrator_rejects_missing_story():
    orchestrator = StoryProductionOrchestrator(
        production_pipeline=FakeProductionPipeline(),
        media_production_pipeline=FakeMediaProductionPipeline(),
    )

    result = orchestrator.process(None)

    assert result.success is False
    assert result.stage == "input"
    assert result.production is None
    assert result.manifest is None
    assert result.errors == [
        "CanonicalStory is required."
    ]
