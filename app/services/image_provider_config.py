from dataclasses import dataclass

from app.settings import Settings


@dataclass(frozen=True)
class ImageProviderConfig:
    provider: str
    output_dir: str
    hf_token: str | None
    hf_model: str
    hf_provider: str


class ImageProviderConfigError(ValueError):
    """Raised when image-provider configuration is invalid."""


class ImageProviderConfigLoader:
    """
    Loads and validates image-provider configuration.

    A fresh Settings instance is created for each load so that
    environment changes are immediately reflected. This is
    particularly useful for tests and explicit configuration
    reloads.
    """

    SUPPORTED_PROVIDERS = {
        "mock",
        "storybook",
        "huggingface",
        "hf",
    }

    @classmethod
    def load(cls) -> ImageProviderConfig:

        settings = Settings()

        provider = (
            settings.image_provider
            .strip()
            .lower()
        )

        output_dir = (
            settings.image_output_dir.strip()
        )

        hf_token = settings.hf_token

        hf_model = (
            settings.hf_image_model.strip()
        )

        hf_provider = (
            settings.hf_image_provider.strip()
        )

        cls._validate(
            provider=provider,
            output_dir=output_dir,
            hf_token=hf_token,
            hf_model=hf_model,
            hf_provider=hf_provider,
        )

        return ImageProviderConfig(
            provider=provider,
            output_dir=output_dir,
            hf_token=hf_token,
            hf_model=hf_model,
            hf_provider=hf_provider,
        )

    @classmethod
    def _validate(
        cls,
        provider: str,
        output_dir: str,
        hf_token: str | None,
        hf_model: str,
        hf_provider: str,
    ) -> None:

        if provider not in cls.SUPPORTED_PROVIDERS:
            raise ImageProviderConfigError(
                f"Unsupported IMAGE_PROVIDER '{provider}'. "
                "Supported providers: mock, storybook, "
                "huggingface, hf."
            )

        if not output_dir:
            raise ImageProviderConfigError(
                "IMAGE_OUTPUT_DIR cannot be empty."
            )

        if provider in {
            "huggingface",
            "hf",
        }:

            if not hf_token or not hf_token.strip():
                raise ImageProviderConfigError(
                    "HF_TOKEN is required. "
                    "Hugging Face API key is required."
                )

            if not hf_model:
                raise ImageProviderConfigError(
                    "HF_IMAGE_MODEL cannot be empty."
                )

            if not hf_provider:
                raise ImageProviderConfigError(
                    "HF_IMAGE_PROVIDER cannot be empty."
                )