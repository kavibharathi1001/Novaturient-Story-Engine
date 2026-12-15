from app.services.huggingface_image_provider import (
    HuggingFaceImageGenerationProvider,
)
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)
from app.services.image_provider_config import (
    ImageProviderConfigLoader,
)
from app.services.mock_image_provider import (
    MockImageGenerationProvider,
)
from app.services.nvidia_nim_image_provider import (
    NvidiaNimImageProvider,
)
from app.services.pollinations_image_provider import (
    PollinationsImageProvider,
)
from app.services.storybook_image_provider import (
    StorybookImageProvider,
)

class ImageProviderFactory:
    """
    Creates the configured image-generation provider.
    """

    @staticmethod
    def create() -> ImageGenerationProvider:

        config = ImageProviderConfigLoader.load()

        if config.provider == "mock":

            return MockImageGenerationProvider(
                output_dir=config.output_dir
            )

        if config.provider == "storybook":
            return StorybookImageProvider(
                output_dir=config.output_dir
            )

        if config.provider == "pollinations":
            return PollinationsImageProvider(
                api_key=config.pollinations_api_key,
                base_url=config.pollinations_base_url,
                model=config.pollinations_model,
                style=config.cartoon_style_preset,
                output_dir=config.output_dir,
            )

        if config.provider in {"nvidia_nim", "nvidia"}:
            if not getattr(config, "nvidia_nim_enabled", False):
                raise ValueError(
                    "NVIDIA NIM image provider access is currently paused "
                    "(set NVIDIA_NIM_ENABLED=true to re-enable). "
                    "Active providers: storybook, huggingface (hf)."
                )
            return NvidiaNimImageProvider(
                api_key=config.nvidia_api_key,
                image_url=config.nvidia_nim_image_url,
                style=config.cartoon_style_preset,
                steps=config.nvidia_nim_steps,
                cfg_scale=config.nvidia_nim_cfg_scale,
                output_dir=config.output_dir,
            )

        if config.provider in {
            "huggingface",
            "hf",
        }:

            return HuggingFaceImageGenerationProvider(
                api_key=config.hf_token,
                model=config.hf_model,
                output_dir=config.output_dir,
                provider=config.hf_provider,
            )

        raise ValueError(
            f"Unsupported image provider "
            f"'{config.provider}'."
        )