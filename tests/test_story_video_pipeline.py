from app.orchestrator.story_video_pipeline import StoryVideoPipeline


class FakeMediaPipeline:
    def process(self, story, production):
        return None


class FakeAudioProvider:
    name = "fake"

    def generate(self, asset):
        raise NotImplementedError(
            "Audio generation is not part of this construction test."
        )


def test_story_video_pipeline_can_be_created():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    assert pipeline is not None
    assert pipeline.media_pipeline is not None
    assert pipeline.audio_pipeline is not None
    assert pipeline.video_pipeline is not None
    assert pipeline.audio_asset_builder is not None
    assert pipeline.audio_manifest_builder is not None


def test_story_id_normalization():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    class Production:
        production_id = "production_test_story"

    assert pipeline._story_id(Production()) == "test_story"


def test_story_id_without_prefix():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    class Production:
        production_id = "test_story"

    assert pipeline._story_id(Production()) == "test_story"