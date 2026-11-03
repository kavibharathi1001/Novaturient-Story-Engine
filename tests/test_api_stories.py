from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class FakeModel:
    def __init__(self, data):
        self.data = data

    def model_dump(self, mode="json"):
        return self.data


def make_source_result(success=True):
    if not success:
        return SimpleNamespace(
            success=False,
            stage="source_validation",
            errors=["Source validation failed."],
            story=None,
        )

    story = FakeModel(
        {
            "metadata": {
                "story_id": "story_test_001",
                "title": "Test Story",
                "tamil_title": "சோதனை கதை",
            },
            "characters": [],
        }
    )

    return SimpleNamespace(
        success=True,
        stage="completed",
        errors=[],
        story=story,
    )


def make_production_result(success=True):
    if not success:
        return SimpleNamespace(
            success=False,
            stage="production_validation",
            errors=["Production validation failed."],
            production=None,
        )

    production = FakeModel(
        {
            "production_id": "production_story_test_001",
            "title": "Test Story",
            "tamil_title": "சோதனை கதை",
            "target_duration_minutes": 8,
            "language": "ta",
            "characters": [],
            "scenes": [],
            "global_visual_style": "Tamil children's 2D cartoon",
            "narration_style": "Tamil children's narration",
            "music_style": "Gentle children's music",
        }
    )

    manifest = FakeModel(
        {
            "story_id": "story_test_001",
            "production_id": "production_story_test_001",
            "assets": [],
        }
    )

    return SimpleNamespace(
        success=True,
        stage="completed",
        errors=[],
        production=production,
        manifest=manifest,
    )


def test_process_story_success(monkeypatch):
    class FakeSourcePipeline:
        def process(self, request):
            assert request.source_type == "original"
            assert request.text == "ஒரு சிறிய சோதனை கதை."
            return make_source_result(success=True)

    class FakeStoryProductionOrchestrator:
        def process(self, story):
            assert story is not None
            return make_production_result(success=True)

    monkeypatch.setattr(
        "app.api.stories.SourcePipeline",
        FakeSourcePipeline,
    )

    monkeypatch.setattr(
        "app.api.stories.StoryProductionOrchestrator",
        FakeStoryProductionOrchestrator,
    )

    response = client.post(
        "/api/v1/stories/process",
        json={
            "source_type": "original",
            "url": None,
            "title": "Test Story",
            "author": "Kadhai Koodu",
            "publisher": None,
            "text": "ஒரு சிறிய சோதனை கதை.",
            "license_name": None,
            "attribution_required": False,
            "attribution_text": None,
            "rights_confirmed": False,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["stage"] == "completed"

    assert data["story"]["metadata"]["story_id"] == "story_test_001"

    assert (
        data["production"]["production_id"]
        == "production_story_test_001"
    )

    assert data["media"]["manifest"]["story_id"] == "story_test_001"


def test_process_story_source_pipeline_failure(monkeypatch):
    class FakeSourcePipeline:
        def process(self, request):
            return make_source_result(success=False)

    class FakeStoryProductionOrchestrator:
        def process(self, story):
            raise AssertionError(
                "Production pipeline must not run when source processing fails."
            )

    monkeypatch.setattr(
        "app.api.stories.SourcePipeline",
        FakeSourcePipeline,
    )

    monkeypatch.setattr(
        "app.api.stories.StoryProductionOrchestrator",
        FakeStoryProductionOrchestrator,
    )

    response = client.post(
        "/api/v1/stories/process",
        json={
            "source_type": "original",
            "text": "ஒரு சோதனை கதை.",
        },
    )

    assert response.status_code == 422

    data = response.json()

    assert data["detail"]["stage"] == "source_validation"

    assert data["detail"]["errors"] == [
        "Source validation failed."
    ]


def test_process_story_production_failure(monkeypatch):
    class FakeSourcePipeline:
        def process(self, request):
            return make_source_result(success=True)

    class FakeStoryProductionOrchestrator:
        def process(self, story):
            return make_production_result(success=False)

    monkeypatch.setattr(
        "app.api.stories.SourcePipeline",
        FakeSourcePipeline,
    )

    monkeypatch.setattr(
        "app.api.stories.StoryProductionOrchestrator",
        FakeStoryProductionOrchestrator,
    )

    response = client.post(
        "/api/v1/stories/process",
        json={
            "source_type": "original",
            "text": "ஒரு சோதனை கதை.",
        },
    )

    assert response.status_code == 422

    data = response.json()

    assert data["detail"]["stage"] == "production_validation"

    assert data["detail"]["errors"] == [
        "Production validation failed."
    ]


def test_process_story_malformed_request():
    response = client.post(
        "/api/v1/stories/process",
        json={
            "source_type": "invalid_source_type",
            "text": "ஒரு சோதனை கதை.",
        },
    )

    assert response.status_code == 422


def test_process_story_missing_request_body():
    response = client.post(
        "/api/v1/stories/process",
    )

    assert response.status_code == 422
    
