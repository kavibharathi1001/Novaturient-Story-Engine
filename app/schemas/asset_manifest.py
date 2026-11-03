from .base import StrictSchemaModel


class AssetManifestEntry(StrictSchemaModel):
    asset_id: str
    story_id: str
    scene_id: str

    asset_type: str
    status: str

    provider: str
    prompt: str

    file_path: str | None

    width: int
    height: int
    aspect_ratio: str

    character_ids: list[str]

    consistency_version: str

    error: str | None = None


class AssetManifest(StrictSchemaModel):
    story_id: str
    production_id: str
    assets: list[AssetManifestEntry]