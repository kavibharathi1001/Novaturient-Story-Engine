from app.orchestrator.media_production_pipeline import (
    MediaProductionPipeline,
)


def test_media_production_pipeline_exists():

    pipeline = MediaProductionPipeline()

    assert pipeline is not None
    assert callable(pipeline.process)


def test_media_production_pipeline_requires_story():

    pipeline = MediaProductionPipeline()

    result = pipeline.process(
        story=None,
        production=None,
    )

    assert result.success is False
    assert result.stage == "input"
    assert "Story is required." in result.errors


def test_media_production_pipeline_requires_production():

    pipeline = MediaProductionPipeline()

    class FakeStory:
        pass

    result = pipeline.process(
        story=FakeStory(),
        production=None,
    )

    assert result.success is False
    assert result.stage == "input"
    assert (
        "ProductionStory is required."
        in result.errors
    )
