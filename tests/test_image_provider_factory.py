import pytest

from app.services.image_provider_factory import (
    ImageProviderFactory,
)
from app.services.mock_image_provider import (
    MockImageGenerationProvider,
)
from app.services.storybook_image_provider import (
    StorybookImageProvider,
)


@pytest.fixture(autouse=True)
def isolate_image_provider_environment(monkeypatch):
    """Prevent local .env settings from leaking into factory tests."""

    for key in (
        "IMAGE_PROVIDER",
        "IMAGE_OUTPUT_DIR",
        "HF_TOKEN",
        "HF_IMAGE_MODEL",
        "HF_IMAGE_PROVIDER",
    ):
        monkeypatch.delenv(key, raising=False)

    from app.settings import Settings

    monkeypatch.setattr(
        Settings,
        "model_config",
        {
            **Settings.model_config,
            "env_file": None,
        },
    )


def test_factory_defaults_to_mock():
    provider = ImageProviderFactory.create()

    assert isinstance(provider, MockImageGenerationProvider)


def test_factory_creates_mock_provider(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROVIDER", "mock")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", str(tmp_path))

    provider = ImageProviderFactory.create()

    assert isinstance(provider, MockImageGenerationProvider)
    assert provider.output_dir == tmp_path


def test_factory_rejects_unknown_provider(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "unknown-provider")

    with pytest.raises(
        ValueError,
        match="Unsupported IMAGE_PROVIDER",
    ):
        ImageProviderFactory.create()


def test_factory_requires_huggingface_token(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "huggingface")

    with pytest.raises(
        ValueError,
        match="Hugging Face API key is required",
    ):
        ImageProviderFactory.create()


def test_factory_creates_storybook_provider(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("IMAGE_PROVIDER", "storybook")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", str(tmp_path))

    provider = ImageProviderFactory.create()

    assert isinstance(provider, StorybookImageProvider)
    assert provider.output_dir == tmp_path