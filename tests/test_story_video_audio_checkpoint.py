from pathlib import Path

from app.orchestrator.story_video_pipeline import StoryVideoPipeline
from app.services.asset_checkpoint_service import AssetCheckpointService


class FakeMediaPipeline:
    def process(self, story, production):
        return None


class FakeAudioProvider:
    name = "fake"

    def generate(self, asset):
        raise NotImplementedError


def test_audio_checkpoint_service_uses_dedicated_directory():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    assert isinstance(
        pipeline.audio_checkpoint_service,
        AssetCheckpointService,
    )

    assert pipeline.audio_checkpoint_service.root_dir == Path(
        "data/checkpoints/audio_assets"
    )


def test_audio_checkpoint_service_can_be_injected(tmp_path):
    checkpoint_service = AssetCheckpointService(
        root_dir=tmp_path / "custom_audio_checkpoints"
    )

    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
        audio_checkpoint_service=checkpoint_service,
    )

    assert pipeline.audio_checkpoint_service is checkpoint_service
    assert pipeline.audio_pipeline.checkpoint_service is checkpoint_service


def test_existing_constructor_remains_compatible():
    pipeline = StoryVideoPipeline(
        media_pipeline=FakeMediaPipeline(),
        audio_provider=FakeAudioProvider(),
    )

    assert pipeline.audio_pipeline is not None
    assert pipeline.audio_checkpoint_service is not None