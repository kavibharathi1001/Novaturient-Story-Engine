from app.orchestrator.audio_asset_pipeline import (
    AudioAssetPipeline,
)
from app.schemas.audio_asset import AudioAssetSpec
from app.services.mock_audio_provider import (
    MockAudioProvider,
)


def test_audio_asset_pipeline_generates_mock_assets(
    tmp_path,
):

    provider = MockAudioProvider(
        output_dir=str(tmp_path)
    )

    pipeline = AudioAssetPipeline(
        audio_provider=provider
    )

    assets = [
        AudioAssetSpec(
            asset_id="S01_narration",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="narration",
            text="வணக்கம்.",
            language="ta",
        )
    ]

    result = pipeline.process(assets)

    assert result.success is True
    assert len(result.assets) == 1
    assert (
        result.assets[0].status
        == "generated"
    )
    assert (
        result.assets[0].file_path
        is not None
    )


def test_audio_asset_pipeline_reports_provider_failure():

    class FailingProvider:

        def generate(self, asset):
            raise RuntimeError(
                "provider failure"
            )

    pipeline = AudioAssetPipeline(
        audio_provider=FailingProvider()
    )

    assets = [
        AudioAssetSpec(
            asset_id="S01_narration",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="narration",
            text="வணக்கம்.",
            language="ta",
        )
    ]

    result = pipeline.process(assets)

    assert result.success is False
    assert len(result.assets) == 1
    assert (
        result.assets[0].status
        == "failed"
    )
    assert len(result.errors) == 1

def test_audio_asset_pipeline_records_fractional_duration(
    tmp_path,
):
    class DurationProvider:
        def generate(self, asset):
            import wave

            output_path = tmp_path / f"{asset.asset_id}.wav"

            sample_rate = 22050
            duration_seconds = 1.5
            frames = int(
                sample_rate * duration_seconds
            )

            with wave.open(
                str(output_path),
                "wb",
            ) as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(
                    b"\x00\x00" * frames
                )

            return str(output_path)

    pipeline = AudioAssetPipeline(
        audio_provider=DurationProvider()
    )

    assets = [
        AudioAssetSpec(
            asset_id="S01_narration",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="narration",
            text="ஒரு கதை தொடங்குகிறது.",
            language="ta",
        )
    ]

    result = pipeline.process(assets)

    assert result.success is True
    assert len(result.assets) == 1

    duration = result.assets[0].duration_seconds

    assert duration is not None
    assert isinstance(duration, float)
    assert abs(duration - 1.5) < 0.01


def test_audio_asset_pipeline_routes_music_and_sfx_without_crashing_tts(tmp_path):
    class StrictSpeechProvider:
        name = "strict_speech"

        def __init__(self):
            self.called_asset_ids = []

        def generate(self, asset):
            if not asset.text or not asset.text.strip():
                raise ValueError(
                    f"Audio asset '{asset.asset_id}' does not contain text."
                )
            self.called_asset_ids.append(asset.asset_id)
            output_path = tmp_path / f"{asset.asset_id}.mock.txt"
            output_path.write_text(asset.text, encoding="utf-8")
            return str(output_path)

    from app.services.asset_checkpoint_service import AssetCheckpointService

    provider = StrictSpeechProvider()
    pipeline = AudioAssetPipeline(
        audio_provider=provider,
        checkpoint_service=AssetCheckpointService(
            root_dir=tmp_path / "checkpoints"
        ),
    )

    assets = [
        AudioAssetSpec(
            asset_id="S01_narration",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="narration",
            text="வணக்கம்.",
            language="ta",
        ),
        AudioAssetSpec(
            asset_id="S01_dialogue_1",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="dialogue",
            text="நலமா?",
            language="ta",
        ),
        AudioAssetSpec(
            asset_id="S01_music",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="music",
            mood="gentle",
            duration_seconds=30,
        ),
        AudioAssetSpec(
            asset_id="S01_sfx_1",
            story_id="story123",
            production_id="production_story123",
            scene_id="S01",
            audio_type="sound_effect",
            sound_description="birds chirping",
        ),
    ]

    result = pipeline.process(assets)

    assert result.success is True
    assert result.errors == []
    assert provider.called_asset_ids == ["S01_narration", "S01_dialogue_1"]
    assert [entry.status for entry in result.assets] == [
        "generated",
        "generated",
        "skipped",
        "skipped",
    ]
    assert result.assets[2].file_path is None
    assert result.assets[3].file_path is None
