from pathlib import Path

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_generation_provider import (
    ImageGenerationProvider,
)


class MockImageGenerationProvider(
    ImageGenerationProvider
):
    """
    Development provider.

    Does not call an external AI service.
    Creates a deterministic placeholder asset path.
    """

    def __init__(
        self,
        output_dir: str = "data/processed/assets",
    ):
        self.output_dir = Path(output_dir)

    def generate(
        self,
        asset: SceneAssetSpec,
    ) -> str:

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = (
            self.output_dir
            / f"{asset.asset_id}.mock.txt"
        )

        output_path.write_text(
            (
                "KADHAI KOODU MOCK IMAGE ASSET\n\n"
                f"Asset ID: {asset.asset_id}\n"
                f"Scene ID: {asset.scene_id}\n"
                f"Type: {asset.asset_type}\n"
                f"Size: {asset.width}x{asset.height}\n"
                f"Aspect Ratio: {asset.aspect_ratio}\n\n"
                "PROMPT:\n"
                f"{asset.prompt}\n\n"
                "NEGATIVE PROMPT:\n"
                f"{asset.negative_prompt or ''}\n"
            ),
            encoding="utf-8",
        )

        return str(output_path)