from dataclasses import dataclass
import logging
from pathlib import Path

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)
from app.services.asset_checkpoint_service import (
    AssetCheckpointService,
)
from app.services.storybook_image_provider import StorybookImageProvider

logger = logging.getLogger(__name__)


@dataclass
class GeneratedAsset:
    asset_id: str
    scene_id: str
    success: bool
    path: str | None
    error: str | None


@dataclass
class MediaAssetPipelineResult:
    success: bool
    assets: list[GeneratedAsset]
    errors: list[str]


class MediaAssetPipeline:
    """
    Generates media assets with optional checkpoint recovery.

    Each asset is processed independently.
    """

    def __init__(
        self,
        image_provider: ImageGenerationProvider,
        checkpoint_service: AssetCheckpointService | None = None,
        production_id: str | None = None,
    ):
        if image_provider is None:
            raise ValueError(
                "Image generation provider is required."
            )

        self.image_provider = image_provider
        self.checkpoint_service = checkpoint_service
        self.production_id = production_id

        if checkpoint_service is not None and not production_id:
            raise ValueError(
                "Production ID is required when checkpointing is enabled."
            )

    def _provider_context(self) -> dict:
        """Capture JSON-safe provider settings for checkpoint isolation."""
        provider = self.image_provider

        context: dict = {
            "provider": getattr(
                provider,
                "name",
                provider.__class__.__name__,
            ),
            "provider_class": (
                f"{provider.__class__.__module__}."
                f"{provider.__class__.__qualname__}"
            ),
        }

        attributes = (
            ("model", "model"),
            ("provider", "api_provider"),
            ("num_inference_steps", "num_inference_steps"),
            ("guidance_scale", "guidance_scale"),
            ("style", "style"),
            ("fallback_mode", "fallback_mode"),
        )

        for attr, key in attributes:
            value = getattr(provider, attr, None)
            if value is not None and isinstance(
                value,
                (str, int, float, bool),
            ):
                context[key] = value

        bg_color = getattr(provider, "background_color", None)
        if isinstance(bg_color, (tuple, list)):
            context["background_color"] = list(bg_color)

        return context

    @staticmethod
    def _is_payment_or_credit_error(exc: Exception) -> bool:
        message = str(exc).lower()
        return (
            "402" in message
            or "payment required" in message
            or "pre-paid credits" in message
        )

    def _fallback_storybook_provider(self) -> StorybookImageProvider:
        output_dir = str(
            getattr(self.image_provider, "output_dir", "data/processed/assets")
        )
        return StorybookImageProvider(output_dir=output_dir)

    def process(
        self,
        assets: list[SceneAssetSpec],
    ) -> MediaAssetPipelineResult:

        if assets is None:
            return MediaAssetPipelineResult(
                success=False,
                assets=[],
                errors=["Scene assets are required."],
            )

        generated: list[GeneratedAsset] = []
        errors: list[str] = []
        provider_context = self._provider_context()
        active_provider = self.image_provider
        active_context = provider_context

        for asset in assets:
            try:
                path = None

                # 1. Try checkpoint recovery.
                if self.checkpoint_service is not None:
                    path = self.checkpoint_service.load_asset(
                        self.production_id,
                        asset,
                        fingerprint_context=active_context,
                    )

                # 2. Generate only when no valid checkpoint exists.
                if path is None:
                    try:
                        path = active_provider.generate(asset)
                    except Exception as gen_exc:
                        if (
                            not isinstance(active_provider, StorybookImageProvider)
                            and self._is_payment_or_credit_error(gen_exc)
                        ):
                            logger.warning(
                                "Hosted image provider failed with billing/credit error for %s (%s); "
                                "falling back to offline StorybookImageProvider.",
                                asset.asset_id,
                                gen_exc,
                            )
                            active_provider = self._fallback_storybook_provider()
                            active_context = {
                                "provider": "storybook",
                                "provider_class": (
                                    f"{active_provider.__class__.__module__}."
                                    f"{active_provider.__class__.__qualname__}"
                                ),
                                "background_color": list(active_provider.background_color),
                            }
                            if self.checkpoint_service is not None:
                                path = self.checkpoint_service.load_asset(
                                    self.production_id,
                                    asset,
                                    fingerprint_context=active_context,
                                )
                            if path is None:
                                path = active_provider.generate(asset)
                        else:
                            raise

                    self._validate_generated_path(
                        path=path,
                        asset_id=asset.asset_id,
                    )

                    # 3. Persist successful generation.
                    if self.checkpoint_service is not None:
                        self.checkpoint_service.save_asset(
                            self.production_id,
                            asset,
                            path,
                            fingerprint_context=active_context,
                        )
                else:
                    self._validate_generated_path(
                        path=path,
                        asset_id=asset.asset_id,
                    )

                generated.append(
                    GeneratedAsset(
                        asset_id=asset.asset_id,
                        scene_id=asset.scene_id,
                        success=True,
                        path=str(path),
                        error=None,
                    )
                )

            except Exception as exc:
                error = f"{asset.asset_id}: {exc}"

                generated.append(
                    GeneratedAsset(
                        asset_id=asset.asset_id,
                        scene_id=asset.scene_id,
                        success=False,
                        path=None,
                        error=str(exc),
                    )
                )

                errors.append(error)

        return MediaAssetPipelineResult(
            success=len(errors) == 0,
            assets=generated,
            errors=errors,
        )

    @staticmethod
    def _validate_generated_path(
        path: str | Path | None,
        asset_id: str,
    ) -> None:

        if path is None:
            raise ValueError(
                f"Image provider returned no output "
                f"path for asset '{asset_id}'."
            )

        if not str(path).strip():
            raise ValueError(
                f"Image provider returned an empty output "
                f"path for asset '{asset_id}'."
            )

        if not AssetCheckpointService.validate_asset_file(path):
            raise ValueError(
                f"Generated image is missing or invalid "
                f"for asset '{asset_id}': {path}"
            )
