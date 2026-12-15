from dataclasses import dataclass
from pathlib import Path

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)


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
    Generates media assets from SceneAssetSpec objects.

    Each asset is processed independently.

    A provider failure affects only the corresponding asset,
    allowing the remaining scenes to continue processing.
    """

    def __init__(
        self,
        image_provider: ImageGenerationProvider,
    ):
        if image_provider is None:
            raise ValueError(
                "Image generation provider is required."
            )

        self.image_provider = image_provider

    def process(
        self,
        assets: list[SceneAssetSpec],
    ) -> MediaAssetPipelineResult:

        if assets is None:
            return MediaAssetPipelineResult(
                success=False,
                assets=[],
                errors=[
                    "Scene assets are required."
                ],
            )

        generated: list[GeneratedAsset] = []
        errors: list[str] = []

        for asset in assets:

            try:
                path = self.image_provider.generate(asset)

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

                error = (
                    f"{asset.asset_id}: "
                    f"{exc}"
                )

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