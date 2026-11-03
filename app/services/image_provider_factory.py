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