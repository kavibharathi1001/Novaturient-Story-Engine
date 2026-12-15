from pathlib import Path

from piper import PiperVoice

from app.schemas.audio_asset import AudioAssetSpec


class PiperAudioProvider:
    """
    Local Tamil TTS provider using Piper + AI4Bharat Rasa Tamil voice.

    Uses the current Piper 1.x API:
        PiperVoice.synthesize(...)
        AudioChunk.audio_int16_bytes
    """

    name = "piper"

    def __init__(
        self,
        model_path: str = "models/piper/ta_IN-rasa_male-medium.onnx",
        output_dir: str = "data/temp/audio_assets",
    ):
        self.model_path = Path(model_path)
        self.output_dir = Path(output_dir)

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Piper model not found: {self.model_path}"
            )

        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Load the model once and reuse it for all audio assets.
        self.voice = PiperVoice.load(str(self.model_path))

    def generate(self, asset: AudioAssetSpec) -> str:
        """
        Generate a WAV file for one audio asset.

        Returns:
            Path to generated WAV file.
        """

        if not asset.text or not asset.text.strip():
            raise ValueError(
                f"Audio asset '{asset.asset_id}' does not contain text."
            )

        output_path = self.output_dir / f"{asset.asset_id}.wav"

        chunks = list(self.voice.synthesize(asset.text))

        if not chunks:
            raise RuntimeError(
                f"Piper generated no audio for asset '{asset.asset_id}'."
            )

        with output_path.open("wb") as raw_file:
            import wave

            with wave.open(raw_file, "wb") as wav_file:
                first_chunk = chunks[0]

                wav_file.setframerate(first_chunk.sample_rate)
                wav_file.setsampwidth(first_chunk.sample_width)
                wav_file.setnchannels(first_chunk.sample_channels)

                for chunk in chunks:
                    wav_file.writeframes(chunk.audio_int16_bytes)

        if not output_path.exists():
            raise RuntimeError(
                f"Piper output file was not created: {output_path}"
            )

        if output_path.stat().st_size <= 44:
            raise RuntimeError(
                f"Piper generated an empty WAV file: {output_path}"
            )

        return str(output_path)
