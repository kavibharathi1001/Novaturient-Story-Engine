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
