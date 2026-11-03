from app.schemas.media_asset import SceneAssetSpec
from app.schemas.production_story import ProductionStory
from app.services.scene_prompt_builder import SceneVisualPrompt


class SceneAssetBuilder:
    """
    Converts validated scene prompts into generation-ready
    media specifications.

    This layer deliberately does not call an external
    image-generation provider.
    """

    def build(
        self,
        production: ProductionStory,
        prompts: list[SceneVisualPrompt],
    ) -> list[SceneAssetSpec]:

        if production is None:
            raise ValueError(
                "ProductionStory is required."
            )

        if prompts is None:
            raise ValueError(
                "Scene prompts are required."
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
                width=1920,
                height=1080,
                aspect_ratio="16:9",
                visual_style=production.global_visual_style,
                consistency_required=True,
                negative_prompt=(
                    "inconsistent character design, "
                    "different clothing, different age, "
                    "different hairstyle, distorted face, "
                    "extra limbs, duplicate characters, "
                    "text, watermark"
                ),
            )

            assets.append(asset)

        return assets