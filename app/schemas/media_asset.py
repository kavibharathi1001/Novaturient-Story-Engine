from .base import StrictSchemaModel


class SceneAssetSpec(StrictSchemaModel):
    asset_id: str
    scene_id: str

    asset_type: str
    prompt: str

    character_ids: list[str]

    width: int
    height: int

    aspect_ratio: str

    visual_style: str

    consistency_required: bool = True

    negative_prompt: str | None = None