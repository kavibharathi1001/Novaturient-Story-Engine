from app.schemas.asset_manifest import (
    AssetManifest,
    AssetManifestEntry,
)
from app.schemas.media_asset import SceneAssetSpec
from app.schemas.production_story import ProductionStory
from app.orchestrator.media_asset_pipeline import (
    GeneratedAsset,
)


class AssetManifestBuilder:
    """
    Creates the canonical manifest describing all generated
    media assets for a production.
    """

    def build(
        self,
        story_id: str,
        production: ProductionStory,
        assets: list[SceneAssetSpec],
        generated_assets: list[GeneratedAsset],
        provider_name: str,
        consistency_version: str = "v1",
    ) -> AssetManifest:

        if not story_id:
            raise ValueError(
                "story_id is required."
            )

        if production is None:
            raise ValueError(
                "ProductionStory is required."
            )

        asset_map = {
            asset.asset_id: asset
            for asset in assets
        }

        entries = []

        for generated in generated_assets:

            source = asset_map.get(
                generated.asset_id
            )

            if source is None:
                raise ValueError(
                    f"Missing source asset "
                    f"'{generated.asset_id}'."
                )

            entries.append(
                AssetManifestEntry(
                    asset_id=generated.asset_id,
                    story_id=story_id,
                    scene_id=generated.scene_id,
                    asset_type=source.asset_type,
                    status=(
                        "completed"
                        if generated.success
                        else "failed"
                    ),
                    provider=provider_name,
                    prompt=source.prompt,
                    file_path=generated.path,
                    width=source.width,
                    height=source.height,
                    aspect_ratio=source.aspect_ratio,
                    character_ids=source.character_ids,
                    consistency_version=(
                        consistency_version
                    ),
                    error=generated.error,
                )
            )

        return AssetManifest(
            story_id=story_id,
            production_id=production.production_id,
            assets=entries,
        )