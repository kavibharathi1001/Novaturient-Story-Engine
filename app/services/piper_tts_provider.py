from pathlib import Path
import subprocess

from app.schemas.audio_asset import AudioAssetSpec


class PiperTTSProvider:
    name = "piper_rasa"

    def __init__(
        self,
        output_dir: str = "data/temp/audio_assets",
        model_path: str = "models/piper/ta_IN-rasa_male-medium.onnx",
    ):
        self.output_dir = Path(output_dir)
        self.model_path = Path(model_path)

    def generate(self, asset: AudioAssetSpec) -> str:
        if not asset.text or not asset.text.strip():
            raise ValueError(
                f"Audio asset '{asset.asset_id}' does not contain text."
            )

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Piper Tamil model not found: {self.model_path}"
            )

        self.output_dir.mkdir(parents=True, exist_ok=True)

        output_path = self.output_dir / f"{asset.asset_id}.wav"

        command = [
            "piper",
            "--model",
            str(self.model_path),
            "--output_file",
            str(output_path),
        ]

        result = subprocess.run(
            command,
            input=asset.text,
            text=True,
            capture_output=True,
            check=False,
        )

        if result.returncode != 0:
            raise RuntimeError(
                "Piper TTS failed:\n"
                f"{result.stderr.strip()}"
            )

        if not output_path.exists():
            raise RuntimeError(
                f"Piper did not create output file: {output_path}"
            )

        if output_path.stat().st_size == 0:
            raise RuntimeError(
                f"Piper created an empty audio file: {output_path}"
            )

        return str(output_path)
    