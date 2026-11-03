import os

from dotenv import load_dotenv

from app.services.edge_tts_provider import EdgeTTSProvider
from app.services.mock_audio_provider import MockAudioProvider
from app.services.piper_audio_provider import PiperAudioProvider


# Load project .env when the factory is used directly.
# Existing process environment variables still take precedence.
load_dotenv(override=False)


class AudioProviderFactory:
    """
    Creates the configured audio provider.

    Supported providers:
        mock
        edge_tts
        piper
    """

    @staticmethod
    def create():
        provider = os.getenv(
            "AUDIO_PROVIDER",
            "mock",
        ).strip().lower()

        output_dir = os.getenv(
            "AUDIO_OUTPUT_DIR",
            "data/temp/audio_assets",
        )

        if provider == "mock":
            return MockAudioProvider(
                output_dir=output_dir,
            )

        if provider in {
            "edge_tts",
            "edge-tts",
            "edge",
        }:
            voice = os.getenv(
                "AUDIO_TTS_VOICE",
                "ta-IN-PallaviNeural",
            )

            return EdgeTTSProvider(
                output_dir=output_dir,
                voice=voice,
            )

        if provider in {
            "piper",
            "piper_tts",
        }:
            model_path = os.getenv(
                "PIPER_MODEL_PATH",
                "models/piper/ta_IN-rasa_male-medium.onnx",
            )

            return PiperAudioProvider(
                model_path=model_path,
                output_dir=output_dir,
            )

        raise ValueError(
            f"Unsupported AUDIO_PROVIDER: {provider}"
        )
