from app.services.audio_provider_factory import (
    AudioProviderFactory,
)
from app.services.edge_tts_provider import (
    EdgeTTSProvider,
)
from app.services.mock_audio_provider import (
    MockAudioProvider,
)


def test_factory_defaults_to_mock(monkeypatch):

    monkeypatch.delenv(
        "AUDIO_PROVIDER",
        raising=False,
    )

    provider = AudioProviderFactory.create()

    assert isinstance(
        provider,
        MockAudioProvider,
    )


def test_factory_creates_mock_provider(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setenv(
        "AUDIO_PROVIDER",
        "mock",
    )

    monkeypatch.setenv(
        "AUDIO_OUTPUT_DIR",
        str(tmp_path),
    )

    provider = AudioProviderFactory.create()

    assert isinstance(
        provider,
        MockAudioProvider,
    )

    assert provider.output_dir == tmp_path


def test_factory_creates_edge_tts_provider(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setenv(
        "AUDIO_PROVIDER",
        "edge_tts",
    )

    monkeypatch.setenv(
        "AUDIO_OUTPUT_DIR",
        str(tmp_path),
    )

    monkeypatch.setenv(
        "AUDIO_TTS_VOICE",
        "ta-IN-PallaviNeural",
    )

    provider = AudioProviderFactory.create()

    assert isinstance(
        provider,
        EdgeTTSProvider,
    )

    assert provider.output_dir == tmp_path

    assert (
        provider.voice
        == "ta-IN-PallaviNeural"
    )


def test_factory_rejects_unknown_provider(
    monkeypatch,
):

    monkeypatch.setenv(
        "AUDIO_PROVIDER",
        "unknown",
    )

    try:
        AudioProviderFactory.create()
        assert False
    except ValueError as exc:
        assert (
            "Unsupported AUDIO_PROVIDER"
            in str(exc)
        )

