import os

from dotenv import dotenv_values

from app.services.edge_tts_provider import EdgeTTSProvider
from app.services.mock_audio_provider import MockAudioProvider
from app.services.piper_audio_provider import PiperAudioProvider


def _seed_audio_env_once() -> None:
    env_values = dotenv_values(".env")
    for key in (
        "AUDIO_PROVIDER",
        "AUDIO_OUTPUT_DIR",
        "AUDIO_TTS_VOICE",
        "PIPER_MODEL_PATH",
    ):
        value = env_values.get(key)
        if value is not None:
            os.environ.setdefault(key, value)


_seed_audio_env_once()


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
