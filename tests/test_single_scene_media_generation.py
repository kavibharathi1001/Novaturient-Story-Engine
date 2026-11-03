from pathlib import Path

from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.schemas.media_asset import SceneAssetSpec
from app.services.mock_image_provider import MockImageGenerationProvider


def test_single_scene_media_generation(tmp_path):
    provider = MockImageGenerationProvider(
        output_dir=str(tmp_path)
    )

    pipeline = MediaAssetPipeline(
        image_provider=provider
    )

    asset = SceneAssetSpec(
        asset_id="scene-001-background",
        scene_id="scene-001",
        asset_type="background",
        prompt=(
            "Tamil children's cartoon village at sunset, "
            "warm family-friendly atmosphere, cinematic composition"
        ),
        character_ids=[],
        width=1280,
        height=720,
        aspect_ratio="16:9",
        visual_style="Tamil children's 2D cartoon",
        consistency_required=True,
        negative_prompt="text, watermark, distorted objects",
    )

    result = pipeline.process(
        assets=[asset]
    )

    assert result.success is True
    assert result.errors == []
    assert len(result.assets) == 1

    generated = result.assets[0]

    assert generated.asset_id == "scene-001-background"
    assert generated.scene_id == "scene-001"
    assert generated.success is True
    assert generated.error is None
    assert generated.path is not None

    output_path = Path(generated.path)

    assert output_path.exists()
    assert output_path.is_file()
