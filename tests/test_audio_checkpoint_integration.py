import wave

from app.orchestrator.audio_asset_pipeline import AudioAssetPipeline
from app.schemas.audio_asset import AudioAssetSpec
from app.services.asset_checkpoint_service import AssetCheckpointService


def make_asset(
    asset_id="S01_narration",
    text="வணக்கம். இது ஒரு கதை.",
):
    return AudioAssetSpec(
        asset_id=asset_id,
        story_id="story123",
        production_id="production_story123",
        scene_id="S01",
        audio_type="narration",
        text=text,
        language="ta",
    )


class CountingMockProvider:
    name = "mock"

    def __init__(self, output_dir):
        from pathlib import Path

        self.output_dir = Path(output_dir)
        self.calls = 0

    def generate(self, asset):
        self.calls += 1
        self.output_dir.mkdir(parents=True, exist_ok=True)

        output_path = (
            self.output_dir / f"{asset.asset_id}.mock.txt"
        )

        output_path.write_text(
            asset.text or "mock audio",
            encoding="utf-8",
        )

        return str(output_path)


def test_audio_checkpoint_reuses_existing_asset(tmp_path):
    provider = CountingMockProvider(tmp_path / "audio")

    checkpoint = AssetCheckpointService(
        root_dir=tmp_path / "checkpoints"
    )

    pipeline = AudioAssetPipeline(
        audio_provider=provider,
        checkpoint_service=checkpoint,
    )

    asset = make_asset()

    first = pipeline.process([asset])
    second = pipeline.process([asset])

    assert first.success is True
    assert second.success is True

    assert provider.calls == 1
    assert first.assets[0].file_path == second.assets[0].file_path


def test_changed_audio_text_regenerates_asset(tmp_path):
    provider = CountingMockProvider(tmp_path / "audio")

    checkpoint = AssetCheckpointService(
        root_dir=tmp_path / "checkpoints"
    )

    pipeline = AudioAssetPipeline(provider, checkpoint)

    first = pipeline.process([
        make_asset(text="முதல் கதை.")
    ])

    second = pipeline.process([
        make_asset(text="மாற்றப்பட்ட கதை.")
    ])

    assert first.success is True
    assert second.success is True
    assert provider.calls == 2


def test_changed_provider_voice_invalidates_checkpoint(tmp_path):
    class VoiceProvider(CountingMockProvider):
        def __init__(self, output_dir, voice):
            super().__init__(output_dir)
            self.voice = voice

    checkpoint = AssetCheckpointService(
        root_dir=tmp_path / "checkpoints"
    )

    provider = VoiceProvider(
        tmp_path / "audio",
        voice="ta-IN-PallaviNeural",
    )

    pipeline = AudioAssetPipeline(provider, checkpoint)
    asset = make_asset()

    first = pipeline.process([asset])

    provider.voice = "ta-IN-ValluvarNeural"

    second = pipeline.process([asset])

    assert first.success is True
    assert second.success is True
    assert provider.calls == 2


def test_corrupted_cached_audio_is_regenerated(tmp_path):
    provider = CountingMockProvider(tmp_path / "audio")

    checkpoint = AssetCheckpointService(
        root_dir=tmp_path / "checkpoints"
    )

    pipeline = AudioAssetPipeline(provider, checkpoint)
    asset = make_asset()

    first = pipeline.process([asset])

    assert first.success is True

    cached_path = first.assets[0].file_path

    with open(cached_path, "w", encoding="utf-8") as file:
        file.write("")

    second = pipeline.process([asset])

    assert second.success is True
    assert provider.calls == 2


def test_failed_asset_does_not_stop_other_assets(tmp_path):
    class PartiallyFailingProvider(CountingMockProvider):
        def generate(self, asset):
            if asset.asset_id == "S01_bad":
                raise RuntimeError("intentional failure")

            return super().generate(asset)

    provider = PartiallyFailingProvider(
        tmp_path / "audio"
    )

    pipeline = AudioAssetPipeline(
        provider,
        AssetCheckpointService(
            root_dir=tmp_path / "checkpoints"
        ),
    )

    result = pipeline.process([
        make_asset(asset_id="S01_bad"),
        make_asset(asset_id="S02_good"),
    ])

    assert result.success is False
    assert len(result.assets) == 2

    assert result.assets[0].status == "failed"
    assert result.assets[1].status == "generated"

    assert len(result.errors) == 1


def test_wav_duration_is_calculated_with_checkpoint(tmp_path):
    class WavProvider:
        name = "test_wav"

        def __init__(self, output_dir):
            from pathlib import Path

            self.output_dir = Path(output_dir)
            self.calls = 0

        def generate(self, asset):
            self.calls += 1
            self.output_dir.mkdir(parents=True, exist_ok=True)

            output_path = (
                self.output_dir / f"{asset.asset_id}.wav"
            )

            sample_rate = 22050
            frames = sample_rate * 2

            with wave.open(str(output_path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(sample_rate)
                audio.writeframes(b"\x00\x00" * frames)

            return str(output_path)

    provider = WavProvider(tmp_path / "audio")

    pipeline = AudioAssetPipeline(
        provider,
        AssetCheckpointService(
            root_dir=tmp_path / "checkpoints"
        ),
    )

    asset = make_asset()

    first = pipeline.process([asset])
    second = pipeline.process([asset])

    assert first.success is True
    assert second.success is True

    assert first.assets[0].duration_seconds == 2.0
    assert second.assets[0].duration_seconds == 2.0

    assert provider.calls == 1