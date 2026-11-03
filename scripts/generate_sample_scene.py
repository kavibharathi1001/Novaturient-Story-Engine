import sys
from pathlib import Path

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.schemas.media_asset import SceneAssetSpec
from app.services.image_provider_factory import ImageProviderFactory


def main() -> None:
    output_dir = PROJECT_ROOT / "data" / "temp" / "api_assets"
    output_dir.mkdir(parents=True, exist_ok=True)

    provider = ImageProviderFactory.create()

    print(f"Image provider: {type(provider).__name__}")

    if "Mock" in type(provider).__name__:
        raise RuntimeError(
            "The mock image provider is active. "
            "Check your image provider configuration in .env."
        )

    asset = SceneAssetSpec(
        asset_id="sample_tamil_cartoon_scene",
        scene_id="sample_scene_001",
        asset_type="scene_image",
        prompt=(
            "A beautiful, child-friendly 3D animated illustration "
            "for a Tamil folktale. An elderly Tamil grandmother "
            "with silver hair tied in a neat bun, wearing a "
            "traditional green saree with a gold border. She stands "
            "outside a traditional Tamil village house surrounded "
            "by green trees and flowering plants. Warm morning "
            "sunlight, expressive character design, detailed "
            "environment, polished family animation, cinematic "
            "composition, no text, no watermark."
        ),
        character_ids=["paati"],
        width=1024,
        height=1024,
        aspect_ratio="1:1",
        visual_style=(
            "Child-friendly 3D animated Tamil storybook, "
            "warm colors, expressive characters, cinematic lighting"
        ),
        consistency_required=True,
        negative_prompt=(
            "blurry, distorted face, deformed hands, duplicate "
            "characters, text, watermark, photorealistic human"
        ),
    )

    print("Generating the sample illustration...")

    generated_path = provider.generate(asset)

    if not generated_path:
        raise RuntimeError("The provider returned no output path.")

    image_path = Path(generated_path)

    if not image_path.is_absolute():
        image_path = PROJECT_ROOT / image_path

    image_path = image_path.resolve()

    if not image_path.is_file():
        raise RuntimeError(
            f"The generated image does not exist: {image_path}"
        )

    if image_path.stat().st_size == 0:
        raise RuntimeError(
            f"The generated image is empty: {image_path}"
        )

    print("\nImage generation succeeded!")
    print(f"Output: {image_path}")
    print(f"Size: {image_path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()