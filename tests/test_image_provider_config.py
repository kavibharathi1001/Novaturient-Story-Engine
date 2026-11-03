import pytest

from app.services.image_provider_config import (
    ImageProviderConfigError,
    ImageProviderConfigLoader,
)


@pytest.fixture(autouse=True)
def isolate_image_provider_environment(monkeypatch):
    """Prevent local .env settings from leaking into configuration tests."""

    for key in (
        "IMAGE_PROVIDER",
        "IMAGE_OUTPUT_DIR",
        "HF_TOKEN",
        "HF_IMAGE_MODEL",
        "HF_IMAGE_PROVIDER",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.chdir(pytest.Path.cwd() if hasattr(pytest, "Path") else __import__("pathlib").Path(__file__).resolve().parents[1])

    # Supply a nonexistent .env path so tests use only the
    # environment variables explicitly configured by each test.
    from app.settings import Settings

    monkeypatch.setattr(
        Settings,
        "model_config",
        {
            **Settings.model_config,
            "env_file": None,
        },
    )


def test_defaults_to_mock():
    config = ImageProviderConfigLoader.load()

    assert config.provider == "mock"


def test_mock_configuration(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "mock")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", "data/test-assets")

    config = ImageProviderConfigLoader.load()

    assert config.provider == "mock"
    assert config.output_dir == "data/test-assets"


def test_unknown_provider_fails(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "unknown")

    with pytest.raises(
        ImageProviderConfigError,
        match="Unsupported IMAGE_PROVIDER",
    ):
        ImageProviderConfigLoader.load()


def test_huggingface_requires_token(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "huggingface")

    with pytest.raises(
        ImageProviderConfigError,
        match="HF_TOKEN is required",
    ):
        ImageProviderConfigLoader.load()


def test_huggingface_configuration(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "test-token")

    config = ImageProviderConfigLoader.load()

    assert config.provider == "huggingface"
    assert config.hf_token == "test-token"
    assert config.hf_model == "black-forest-labs/FLUX.1-schnell"


def test_storybook_configuration(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "storybook")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", "data/storybook-assets")

    config = ImageProviderConfigLoader.load()

    assert config.provider == "storybook"
    assert config.output_dir == "data/storybook-assets"