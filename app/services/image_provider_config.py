from dataclasses import dataclass

from app.settings import Settings


@dataclass(frozen=True)
class ImageProviderConfig:
    provider: str
    output_dir: str
    hf_token: str | None
    hf_model: str
    hf_provider: str
    pollinations_api_key: str | None = None
    pollinations_base_url: str = "https://gen.pollinations.ai"
    pollinations_model: str = "black-forest-labs/flux.1-schnell"
    cartoon_style_preset: str = "ghibli_2d"
    nvidia_api_key: str | None = None
    nvidia_nim_enabled: bool = False
    nvidia_nim_image_url: str = (
        "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    )
    nvidia_nim_steps: int = 30
    nvidia_nim_cfg_scale: float = 3.5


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
        "pollinations",
        "nvidia_nim",
        "nvidia",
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

        pollinations_api_key = settings.pollinations_api_key
        pollinations_base_url = settings.pollinations_base_url.strip()
        pollinations_model = settings.pollinations_model.strip()
        cartoon_style_preset = settings.cartoon_style_preset.strip().lower()
        nvidia_api_key = settings.nvidia_api_key or settings.nvidia_nim_api_key
        nvidia_nim_image_url = settings.nvidia_nim_image_url.strip()
        nvidia_nim_steps = settings.nvidia_nim_steps
        nvidia_nim_cfg_scale = settings.nvidia_nim_cfg_scale

        cls._validate(
            provider=provider,
            output_dir=output_dir,
            hf_token=hf_token,
            hf_model=hf_model,
            hf_provider=hf_provider,
            pollinations_base_url=pollinations_base_url,
            pollinations_model=pollinations_model,
            nvidia_nim_image_url=nvidia_nim_image_url,
        )

        return ImageProviderConfig(
            provider=provider,
            output_dir=output_dir,
            hf_token=hf_token,
            hf_model=hf_model,
            hf_provider=hf_provider,
            pollinations_api_key=pollinations_api_key,
            pollinations_base_url=pollinations_base_url,
            pollinations_model=pollinations_model,
            cartoon_style_preset=cartoon_style_preset,
            nvidia_api_key=nvidia_api_key,
            nvidia_nim_enabled=settings.nvidia_nim_enabled,
            nvidia_nim_image_url=nvidia_nim_image_url,
            nvidia_nim_steps=nvidia_nim_steps,
            nvidia_nim_cfg_scale=nvidia_nim_cfg_scale,
        )

    @classmethod
    def _validate(
        cls,
        provider: str,
        output_dir: str,
        hf_token: str | None,
        hf_model: str,
        hf_provider: str,
        pollinations_base_url: str = "https://gen.pollinations.ai",
        pollinations_model: str = "black-forest-labs/flux.1-schnell",
        nvidia_nim_image_url: str = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein",
    ) -> None:

        if provider not in cls.SUPPORTED_PROVIDERS:
            raise ImageProviderConfigError(
                f"Unsupported IMAGE_PROVIDER '{provider}'. "
                "Supported providers: mock, storybook, "
                "huggingface, hf, pollinations, nvidia_nim, nvidia."
            )

        if not output_dir:
            raise ImageProviderConfigError(
                "IMAGE_OUTPUT_DIR cannot be empty."
            )

        if provider == "pollinations":
            if not pollinations_base_url:
                raise ImageProviderConfigError(
                    "POLLINATIONS_BASE_URL cannot be empty."
                )
            if not pollinations_model:
                raise ImageProviderConfigError(
                    "POLLINATIONS_MODEL cannot be empty."
                )

        if provider in {"nvidia_nim", "nvidia"}:
            if not nvidia_nim_image_url:
                raise ImageProviderConfigError(
                    "NVIDIA_NIM_IMAGE_URL cannot be empty."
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