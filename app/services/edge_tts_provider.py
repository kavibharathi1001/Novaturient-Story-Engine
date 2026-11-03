from pathlib import Path

import edge_tts

from app.schemas.audio_asset import AudioAssetSpec


class EdgeTTSProvider:
    """
    Microsoft Edge neural TTS provider.

    Supports Tamil voices without requiring an Azure API key.

    Default:
        ta-IN-PallaviNeural

    Available Indian Tamil voices include:
        ta-IN-PallaviNeural
        ta-IN-ValluvarNeural
    """

    name = "edge_tts"

    DEFAULT_VOICE = "ta-IN-PallaviNeural"

    def __init__(
        self,
        output_dir: str = "data/temp/audio_assets",
        voice: str = DEFAULT_VOICE,
        rate: str = "+0%",
        volume: str = "+0%",
        pitch: str = "+0Hz",
    ):
        self.output_dir = Path(output_dir)
        self.voice = voice
        self.rate = rate
        self.volume = volume
        self.pitch = pitch

    def generate(
        self,
        asset: AudioAssetSpec,
    ) -> str:

        if asset.text is None or not asset.text.strip():
            raise ValueError(
                f"Audio asset '{asset.asset_id}' "
                "does not contain text."
            )

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = (
            self.output_dir
            / f"{asset.asset_id}.mp3"
        )

        voice = (
            asset.voice_id
            or self.voice
        )

        communicator = edge_tts.Communicate(
            text=asset.text,
            voice=voice,
            rate=self.rate,
            volume=self.volume,
            pitch=self.pitch,
        )

        communicator.save_sync(
            str(output_path)
        )

        if not output_path.exists():
            raise RuntimeError(
                "Edge TTS completed but did not "
                "produce an audio file."
            )

        if output_path.stat().st_size == 0:
            raise RuntimeError(
                "Edge TTS produced an empty audio file."
            )

        return str(output_path)
