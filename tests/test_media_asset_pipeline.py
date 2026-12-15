from app.orchestrator.media_asset_pipeline import (
    MediaAssetPipeline,
)
from app.services.mock_image_provider import (
    MockImageGenerationProvider,
)


def test_media_asset_pipeline_exists():

    pipeline = MediaAssetPipeline(
        image_provider=MockImageGenerationProvider()
    )

    assert pipeline is not None
    assert callable(pipeline.process)


def test_media_asset_pipeline_requires_provider():

    try:

        MediaAssetPipeline(
            image_provider=None
        )

        assert False, "Expected ValueError"

    except ValueError as exc:

        assert (
            "Image generation provider is required"
            in str(exc)
        )


def test_media_asset_pipeline_requires_assets():

    pipeline = MediaAssetPipeline(
        image_provider=MockImageGenerationProvider()
    )

    result = pipeline.process(None)

    assert result.success is False
    assert result.assets == []
    assert result.errors


def test_media_asset_pipeline_empty_assets():

    pipeline = MediaAssetPipeline(
        image_provider=MockImageGenerationProvider()
    )

    result = pipeline.process([])

    assert result.success is True
    assert result.assets == []
    assert result.errors == []


def test_media_asset_pipeline_falls_back_to_storybook_on_402_payment_required(tmp_path):
    from pathlib import Path
    from app.schemas.media_asset import SceneAssetSpec
    from app.services.asset_checkpoint_service import AssetCheckpointService
    from app.services.image_generation_provider import ImageGenerationProvider

    class PaymentFailingProvider(ImageGenerationProvider):
        name = "huggingface"

        def __init__(self, output_dir):
            self.output_dir = output_dir

        def generate(self, asset):
            raise RuntimeError(
                "Client error '402 Payment Required' for url "
                "'https://router.huggingface.co/fal-ai/fal-ai/flux/schnell'. "
                "Purchase pre-paid credits to continue using Inference Providers."
            )

    checkpoint = AssetCheckpointService(root_dir=tmp_path / "checkpoints")
    pipeline = MediaAssetPipeline(
        image_provider=PaymentFailingProvider(tmp_path / "out"),
        checkpoint_service=checkpoint,
        production_id="prod_402_fallback",
    )

    asset = SceneAssetSpec(
        asset_id="asset_scene_001",
        scene_id="scene_001",
        asset_type="image",
        prompt="Kind Tamil grandmother watering jasmine plants.",
        character_ids=["paati"],
        width=256,
        height=256,
        aspect_ratio="1:1",
        visual_style="Tamil storybook",
        consistency_required=True,
    )

    result = pipeline.process([asset])
    assert result.success is True
    assert result.errors == []
    assert len(result.assets) == 1
    assert result.assets[0].success is True
    assert Path(result.assets[0].path).is_file()
