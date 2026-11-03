from pathlib import Path

from app.schemas.audio_asset import AudioAssetSpec


class MockAudioProvider:
    """
    Development audio provider.

    Creates deterministic placeholder files.

    This allows the audio pipeline to be tested without
    external TTS/music APIs.
    """

    name = "mock"

    def __init__(
        self,
        output_dir: str = "data/temp/audio_assets",
    ):
        self.output_dir = Path(output_dir)

    def generate(
        self,
        asset: AudioAssetSpec,
    ) -> str:

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = (
            self.output_dir
            / f"{asset.asset_id}.mock.txt"
        )

        content = [
            "KADHAI KOODU AUDIO PLACEHOLDER",
            "",
            f"asset_id={asset.asset_id}",
            f"scene_id={asset.scene_id}",
            f"audio_type={asset.audio_type}",
            f"language={asset.language}",
            f"character_id={asset.character_id}",
            f"text={asset.text}",
            f"mood={asset.mood}",
            f"sound_description={asset.sound_description}",
        ]

        output_path.write_text(
            "\n".join(content),
            encoding="utf-8",
        )

        return str(output_path)