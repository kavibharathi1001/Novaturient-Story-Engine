import wave

import pytest
from PIL import Image

from app.services.asset_checkpoint_service import (
    AssetCheckpointError,
    AssetCheckpointService,
)


@pytest.fixture
def service(tmp_path):
    return AssetCheckpointService(tmp_path / "checkpoints")


@pytest.fixture
def asset():
    return {
        "asset_id": "asset_scene_01",
        "prompt": "A grandmother in a village",
        "width": 1920,
        "height": 1080,
        "visual_style": "storybook",
    }


@pytest.fixture
def png_file(tmp_path):
    path = tmp_path / "scene.png"
    Image.new("RGB", (32, 32)).save(path)
    return path


def test_fingerprint_is_deterministic(service, asset):
    assert service.fingerprint_asset(asset) == (
        service.fingerprint_asset(dict(reversed(list(asset.items()))))
    )


def test_save_and_load_asset(service, asset, png_file):
    service.save_asset("production_01", asset, png_file)

    cached = service.load_asset("production_01", asset)

    assert cached == str(png_file.resolve())


def test_changed_asset_fingerprint_is_not_reused(
    service, asset, png_file
):
    service.save_asset("production_01", asset, png_file)

    changed = {
        **asset,
        "prompt": "A grandmother in a city",
    }

    assert service.load_asset("production_01", changed) is None


def test_productions_are_isolated(service, asset, png_file):
    service.save_asset("production_01", asset, png_file)

    assert service.load_asset("production_02", asset) is None


def test_missing_file_is_not_reused(service, asset, png_file):
    service.save_asset("production_01", asset, png_file)
    png_file.unlink()

    assert service.load_asset("production_01", asset) is None


def test_corrupt_checkpoint_is_not_reused(
    service, asset, png_file
):
    checkpoint = service.save_asset(
        "production_01", asset, png_file
    )

    checkpoint.write_text("{invalid json", encoding="utf-8")

    assert service.load_asset("production_01", asset) is None


def test_invalid_png_is_rejected(service, asset, tmp_path):
    invalid_file = tmp_path / "invalid.png"
    invalid_file.write_text("not an image", encoding="utf-8")

    with pytest.raises(AssetCheckpointError):
        service.save_asset(
            "production_01", asset, invalid_file
        )


def test_wav_validation(tmp_path):
    wav_file = tmp_path / "audio.wav"

    with wave.open(str(wav_file), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 160)

    assert AssetCheckpointService.validate_asset_file(wav_file)


def test_invalidate_asset(service, asset, png_file):
    service.save_asset("production_01", asset, png_file)

    assert service.invalidate_asset(
        "production_01", "asset_scene_01"
    )

    assert service.load_asset("production_01", asset) is None


def test_invalid_production_id_is_rejected(service, asset):
    with pytest.raises(ValueError):
        service.load_asset("../outside", asset)
