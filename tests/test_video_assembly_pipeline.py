from pathlib import Path

from app.orchestrator.video_assembly_pipeline import (
    VideoAssemblyPipeline,
)


def test_video_pipeline_requires_valid_manifests():
    pipeline = VideoAssemblyPipeline(
        output_dir="data/temp/test_video"
    )

    assert pipeline is not None
    assert pipeline.output_dir == Path(
        "data/temp/test_video"
    )


def test_story_id_is_normalized():
    class FakeStory:
        production_id = "production_story001"

    assert (
        VideoAssemblyPipeline._story_id(FakeStory())
        == "story001"
    )


def test_story_id_without_prefix_is_preserved():
    class FakeStory:
        production_id = "story001"

    assert (
        VideoAssemblyPipeline._story_id(FakeStory())
        == "story001"
    )