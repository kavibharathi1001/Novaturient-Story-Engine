from pathlib import Path

import pytest

from app.schemas.media_asset import SceneAssetSpec
from app.services.huggingface_image_provider import (
    HuggingFaceImageGenerationProvider,
)


def test_huggingface_provider_requires_api_key():
    with pytest.raises(ValueError):
        HuggingFaceImageGenerationProvider(
            api_key=""
        )


def test_huggingface_provider_initializes(tmp_path):
    provider = HuggingFaceImageGenerationProvider(
        api_key="test-token",
        output_dir=str(tmp_path),
    )

    assert provider.model == (
        "black-forest-labs/FLUX.1-schnell"
    )
    assert provider.output_dir == Path(tmp_path)


def test_huggingface_provider_saves_image(
    tmp_path,
    monkeypatch,
):

    class FakeImage:

        def save(self, path):
            Path(path).write_bytes(
                b"fake-image-data"
            )

    class FakeClient:

        def text_to_image(self, **kwargs):
            assert kwargs["model"] == (
                "black-forest-labs/FLUX.1-schnell"
            )

            assert kwargs["width"] == 1920
            assert kwargs["height"] == 1080

            return FakeImage()

    provider = HuggingFaceImageGenerationProvider(
        api_key="test-token",
        output_dir=str(tmp_path),
    )

    provider.client = FakeClient()

    asset = SceneAssetSpec(
        asset_id="asset_S1",
        scene_id="S1",
        asset_type="image",
        prompt="A Tamil village at sunrise.",
        character_ids=[],
        width=1920,
        height=1080,
        aspect_ratio="16:9",
        visual_style="children's animation",
        consistency_required=True,
        negative_prompt="text, watermark",
    )

    result = provider.generate(asset)

    assert result.endswith(
        "asset_S1.png"
    )

    assert Path(result).exists()
    assert Path(result).stat().st_size > 0
