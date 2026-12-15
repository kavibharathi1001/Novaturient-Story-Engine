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

        if config.provider == "storybook":
            return ImageProviderHealth(
                provider="storybook",
                configured=True,
                available=True,
                message="Storybook offline image provider is ready.",
            )

        if config.provider in {"huggingface", "hf"}:
            return ImageProviderHealth(
                provider="huggingface",
                configured=True,
                available=True,
                message="Hugging Face image provider is configured.",
            )

        if config.provider == "pollinations":
            configured = bool(
                config.pollinations_api_key
                and config.pollinations_api_key.strip()
            )
            return ImageProviderHealth(
                provider="pollinations",
                configured=configured,
                available=configured,
                message=(
                    "Pollinations image provider is configured."
                    if configured
                    else "POLLINATIONS_API_KEY is not configured."
                ),
            )

        if config.provider in {"nvidia_nim", "nvidia"}:
            configured = bool(
                config.nvidia_api_key
                and config.nvidia_api_key.strip()
            )
            enabled = bool(getattr(config, "nvidia_nim_enabled", False))
            available = configured and enabled
            if not enabled:
                message = (
                    "NVIDIA NIM image provider access is paused. "
                    "Use 'storybook' or 'huggingface' ('hf')."
                )
            elif not configured:
                message = "NVIDIA_API_KEY is not configured."
            else:
                message = "NVIDIA NIM image provider is configured."
            return ImageProviderHealth(
                provider="nvidia_nim",
                configured=configured,
                available=available,
                message=message,
            )

        return ImageProviderHealth(
            provider=config.provider,
            configured=True,
            available=False,
            message="Image provider is not available.",
        )