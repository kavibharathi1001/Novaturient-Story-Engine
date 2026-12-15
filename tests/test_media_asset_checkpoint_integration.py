from pathlib import Path

import pytest
from PIL import Image

from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.schemas.media_asset import SceneAssetSpec
from app.services.asset_checkpoint_service import AssetCheckpointService


class CountingImageProvider:
    """Offline image provider used only for checkpoint tests."""

    def __init__(self, output_dir: Path, fail_ids=None):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.calls = []
        self.fail_ids = set(fail_ids or [])

    def generate(self, asset):
        self.calls.append(asset.asset_id)

        if asset.asset_id in self.fail_ids:
            raise RuntimeError("Simulated image generation failure")

        path = self.output_dir / f"{asset.asset_id}.png"

        Image.new(
            "RGB",
            (32, 32),
            color="white",
        ).save(path)

        return str(path)


def make_asset(
    asset_id="asset_scene_01",
    prompt="A grandmother in a village",
):
    return SceneAssetSpec(
        asset_id=asset_id,
        scene_id=asset_id.replace("asset_", ""),
        asset_type="image",
        prompt=prompt,
        character_ids=["grandmother"],
        width=1920,
        height=1080,
        aspect_ratio="16:9",
        visual_style="storybook",
        consistency_required=True,
        negative_prompt="blurry",
    )


@pytest.fixture
def checkpoint_service(tmp_path):
    return AssetCheckpointService(
        root_dir=tmp_path / "checkpoints"
    )


def test_image_is_reused_on_second_run(
    tmp_path,
    checkpoint_service,
):
    provider = CountingImageProvider(tmp_path / "images")

    pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    asset = make_asset()

    first = pipeline.process([asset])
    second = pipeline.process([asset])

    assert first.success is True
    assert second.success is True
    assert len(provider.calls) == 1
    assert first.assets[0].path == second.assets[0].path


def test_changed_prompt_regenerates_image(
    tmp_path,
    checkpoint_service,
):
    provider = CountingImageProvider(tmp_path / "images")

    pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    original = make_asset()

    changed = original.model_copy(
        update={"prompt": "A grandmother near a river"}
    )

    first = pipeline.process([original])
    second = pipeline.process([changed])

    assert first.success is True
    assert second.success is True
    assert len(provider.calls) == 2


def test_missing_png_is_regenerated(
    tmp_path,
    checkpoint_service,
):
    provider = CountingImageProvider(tmp_path / "images")

    pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    asset = make_asset()

    first = pipeline.process([asset])

    generated_path = Path(first.assets[0].path)
    assert generated_path.is_file()

    generated_path.unlink()

    second = pipeline.process([asset])

    assert second.success is True
    assert Path(second.assets[0].path).is_file()
    assert len(provider.calls) == 2


def test_failed_asset_does_not_stop_other_assets(
    tmp_path,
    checkpoint_service,
):
    provider = CountingImageProvider(
        tmp_path / "images",
        fail_ids={"asset_scene_01"},
    )

    pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    assets = [
        make_asset("asset_scene_01"),
        make_asset("asset_scene_02", "A village house"),
    ]

    result = pipeline.process(assets)

    assert result.success is False
    assert len(result.assets) == 2

    assert result.assets[0].success is False
    assert result.assets[1].success is True

    assert result.assets[1].path is not None
    assert Path(result.assets[1].path).is_file()


def test_different_production_generates_separate_asset(
    tmp_path,
    checkpoint_service,
):
    provider = CountingImageProvider(tmp_path / "images")
    asset = make_asset()

    first_pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    second_pipeline = MediaAssetPipeline(
        image_provider=provider,
        checkpoint_service=checkpoint_service,
        production_id="production_02",
    )

    first = first_pipeline.process([asset])
    second = second_pipeline.process([asset])

    assert first.success is True
    assert second.success is True
    assert len(provider.calls) == 2


def test_switching_image_provider_invalidates_checkpoint(
    tmp_path,
    checkpoint_service,
):
    class NamedImageProvider(CountingImageProvider):
        def __init__(self, output_dir: Path, name: str):
            super().__init__(output_dir)
            self.name = name

    asset = make_asset()

    storybook_provider = NamedImageProvider(tmp_path / "sb", name="storybook")
    hf_provider = NamedImageProvider(tmp_path / "hf", name="huggingface")

    first_pipeline = MediaAssetPipeline(
        image_provider=storybook_provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )
    second_pipeline = MediaAssetPipeline(
        image_provider=hf_provider,
        checkpoint_service=checkpoint_service,
        production_id="production_01",
    )

    first = first_pipeline.process([asset])
    assert first.success is True
    assert len(storybook_provider.calls) == 1

    # Same provider reuses checkpoint.
    repeat = first_pipeline.process([asset])
    assert repeat.success is True
    assert len(storybook_provider.calls) == 1

    # Different provider invalidates stale checkpoint and regenerates.
    second = second_pipeline.process([asset])
    assert second.success is True
    assert len(hf_provider.calls) == 1
    assert first.assets[0].path != second.assets[0].path
