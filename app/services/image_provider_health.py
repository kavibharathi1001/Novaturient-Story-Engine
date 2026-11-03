from dataclasses import dataclass

from app.services.image_provider_config import (
    ImageProviderConfigLoader,
    ImageProviderConfigError,
)


@dataclass(frozen=True)
class ImageProviderHealth:
    provider: str
    configured: bool
    available: bool
    message: str


class ImageProviderHealthService:
    @classmethod
    def check(cls) -> ImageProviderHealth:
        try:
            config = ImageProviderConfigLoader.load()
        except ImageProviderConfigError as exc:
            return ImageProviderHealth(
                provider="unknown",
                configured=False,
                available=False,
                message=str(exc),
            )

        if config.provider == "mock":
            return ImageProviderHealth(
                provider="mock",
                configured=True,
                available=True,
                message="Mock image provider is ready.",
            )

        if config.provider in {"huggingface", "hf"}:
            return ImageProviderHealth(
                provider="huggingface",
                configured=True,
                available=True,
                message="Hugging Face image provider is configured.",
            )

        return ImageProviderHealth(
            provider=config.provider,
            configured=True,
            available=False,
            message="Image provider is not available.",
        )