from app.schemas.media_asset import SceneAssetSpec
from app.schemas.production_story import ProductionStory
from app.services.scene_prompt_builder import (
    DEFAULT_NEGATIVE_PROMPT,
    SceneVisualPrompt,
)
from app.settings import get_story_format_profile


class SceneAssetBuilder:
    """
    Converts validated scene prompts into generation-ready
    media specifications.

    This layer deliberately does not call an external
    image-generation provider.
    """

    def __init__(
        self,
        story_format: str = "standard",
        short_aspect_ratio: str | None = None,
    ) -> None:
        self.story_format = (story_format or "standard").strip().lower()
        self.short_aspect_ratio = short_aspect_ratio

    def build(
        self,
        production: ProductionStory,
        prompts: list[SceneVisualPrompt],
        story_format: str | None = None,
        short_aspect_ratio: str | None = None,
    ) -> list[SceneAssetSpec]:

        if production is None:
            raise ValueError(
                "ProductionStory is required."
            )

        if prompts is None:
            raise ValueError(
                "Scene prompts are required."
            )

        profile = get_story_format_profile(
            story_format or self.story_format,
            short_aspect_ratio=short_aspect_ratio or self.short_aspect_ratio,
        )

        prompt_map = {
            item.scene_id: item
            for item in prompts
        }

        assets = []

        for scene in production.scenes:

            scene_prompt = prompt_map.get(
                scene.scene_id
            )

            if scene_prompt is None:
                raise ValueError(
                    f"Missing visual prompt for "
                    f"scene '{scene.scene_id}'."
                )

            asset = SceneAssetSpec(
                asset_id=f"asset_{scene.scene_id}",
                scene_id=scene.scene_id,
                asset_type="image",
                prompt=scene_prompt.prompt,
                character_ids=scene_prompt.character_ids,
                width=profile.width,
                height=profile.height,
                aspect_ratio=profile.aspect_ratio,
                visual_style=production.global_visual_style,
                consistency_required=True,
                negative_prompt=(
                    getattr(scene_prompt, "negative_prompt", None)
                    or DEFAULT_NEGATIVE_PROMPT
                ),
            )

            assets.append(asset)

        return assets