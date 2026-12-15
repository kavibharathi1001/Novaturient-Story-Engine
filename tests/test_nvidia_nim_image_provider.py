import base64
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import pytest

from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.schemas.media_asset import SceneAssetSpec
from app.services.asset_checkpoint_service import AssetCheckpointService
from app.services.image_provider_factory import ImageProviderFactory
from app.services.image_provider_health import ImageProviderHealthService
from app.services.nvidia_nim_image_provider import NvidiaNimImageProvider
from app.services.storybook_image_provider import StorybookImageProvider
from app.settings import Settings


@pytest.fixture(autouse=True)
def isolate_nvidia_nim_env(monkeypatch):
    for key in (
        "IMAGE_PROVIDER",
        "IMAGE_OUTPUT_DIR",
        "NVIDIA_API_KEY",
        "NVIDIA_NIM_API_KEY",
        "NVIDIA_NIM_ENABLED",
        "NVIDIA_NIM_IMAGE_URL",
        "NVIDIA_NIM_STEPS",
        "NVIDIA_NIM_CFG_SCALE",
        "CARTOON_STYLE_PRESET",
        "HF_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setattr(
        Settings,
        "model_config",
        {**Settings.model_config, "env_file": None},
    )


def _b64_png(width: int = 1024, height: int = 1024) -> str:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(235, 195, 145)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _make_asset(
    *,
    asset_id: str = "asset_scene_001",
    scene_id: str = "scene_001",
    width: int = 1080,
    height: int = 1920,
    aspect_ratio: str = "9:16",
    prompt: str = "Kind Tamil grandmother watering jasmine plants in a sunlit village courtyard.",
) -> SceneAssetSpec:
    return SceneAssetSpec(
        asset_id=asset_id,
        scene_id=scene_id,
        asset_type="image",
        prompt=prompt,
        character_ids=["paati"],
        width=width,
        height=height,
        aspect_ratio=aspect_ratio,
        visual_style="Warm South Indian storybook",
        consistency_required=True,
    )


def test_nvidia_nim_posts_1024_payload_fits_9_16_and_16_9_and_caps_prompt(tmp_path):
    provider = NvidiaNimImageProvider(
        api_key="nvapi-test-secret",
        style="ghibli_2d",
        steps=28,
        cfg_scale=3.5,
        output_dir=str(tmp_path),
    )
    assert provider.model == "black-forest-labs/flux-3-image-klein"
    assert (
        provider.image_url
        == "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    )

    sample_b64 = _b64_png(1024, 1024)
    captured_calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        captured_calls.append({"url": url, "json": json, "headers": headers})
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"artifacts": [{"base64": sample_b64}]},
        )

    long_prompt = "Village courtyard with jasmine vines. " * 90  # > 2000 chars
    asset_9_16 = _make_asset(
        asset_id="asset_short_001",
        width=1080,
        height=1920,
        aspect_ratio="9:16",
        prompt=long_prompt,
    )
    asset_16_9 = _make_asset(
        asset_id="asset_std_001",
        width=1920,
        height=1080,
        aspect_ratio="16:9",
    )

    with patch("app.services.nvidia_nim_image_provider.httpx.post", side_effect=fake_post):
        out_9_16 = Path(provider.generate(asset_9_16))
        out_16_9 = Path(provider.generate(asset_16_9))

    assert out_9_16.is_file()
    with Image.open(out_9_16) as img_v:
        assert img_v.format == "PNG"
        assert img_v.size == (1080, 1920)

    assert out_16_9.is_file()
    with Image.open(out_16_9) as img_h:
        assert img_h.format == "PNG"
        assert img_h.size == (1920, 1080)

    first = captured_calls[0]
    assert first["url"] == (
        "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    )
    assert first["headers"]["Authorization"] == "Bearer nvapi-test-secret"
    assert first["json"]["width"] == 1024
    assert first["json"]["height"] == 1024
    assert first["json"]["steps"] == 28
    assert first["json"]["cfg_scale"] == 3.5
    assert first["json"]["samples"] == 1
    assert isinstance(first["json"]["seed"], int) and first["json"]["seed"] >= 0
    assert len(first["json"]["prompt"]) <= 1950
    assert "zero text/watermarks" in first["json"]["prompt"]


def test_nvidia_nim_missing_key_429_retries_and_secret_redaction(tmp_path):
    with pytest.raises(ValueError, match="NVIDIA_API_KEY is required"):
        NvidiaNimImageProvider(api_key="", output_dir=str(tmp_path))

    sleeps = []
    provider = NvidiaNimImageProvider(
        api_key="nvapi-super-secret-xyz",
        style="pixar_3d",
        output_dir=str(tmp_path),
        max_retries=3,
        retry_wait=1.5,
        sleeper=sleeps.append,
    )
    sample_b64 = _b64_png(256, 256)
    responses = [
        SimpleNamespace(status_code=429, json=lambda: {}),
        SimpleNamespace(status_code=502, json=lambda: {}),
        SimpleNamespace(status_code=200, json=lambda: {"data": [{"b64_json": sample_b64}]}),
    ]

    with patch(
        "app.services.nvidia_nim_image_provider.httpx.post",
        side_effect=responses,
    ) as mock_post:
        out = provider.generate(_make_asset(width=256, height=256, aspect_ratio="1:1"))

    assert Path(out).is_file()
    assert mock_post.call_count == 3
    assert sleeps == [1.5, 3.0]

    with patch(
        "app.services.nvidia_nim_image_provider.httpx.post",
        return_value=SimpleNamespace(status_code=401, json=lambda: {}),
    ):
        with pytest.raises(RuntimeError) as exc_info:
            provider.generate(_make_asset(width=256, height=256, aspect_ratio="1:1"))
    assert "nvapi-super-secret-xyz" not in str(exc_info.value)


def test_factory_health_and_checkpoint_invalidation_for_nvidia_nim(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("IMAGE_PROVIDER", "nvidia_nim")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", str(tmp_path / "out"))

    health_missing = ImageProviderHealthService.check()
    assert health_missing.provider == "nvidia_nim"
    assert health_missing.configured is False
    assert health_missing.available is False

    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "nvapi-valid-key-001")
    monkeypatch.setenv("CARTOON_STYLE_PRESET", "indian_storybook")

    # By default NVIDIA NIM access is paused cleanly without removing code.
    health_paused = ImageProviderHealthService.check()
    assert health_paused.provider == "nvidia_nim"
    assert health_paused.configured is True
    assert health_paused.available is False
    with pytest.raises(ValueError, match="paused"):
        ImageProviderFactory.create()

    # Storybook and Hugging Face ('hf') remain active and available.
    monkeypatch.setenv("IMAGE_PROVIDER", "storybook")
    sb_health = ImageProviderHealthService.check()
    assert sb_health.provider == "storybook"
    assert sb_health.available is True
    assert isinstance(ImageProviderFactory.create(), StorybookImageProvider)

    monkeypatch.setenv("IMAGE_PROVIDER", "hf")
    monkeypatch.setenv("HF_TOKEN", "hf_test_token")
    hf_health = ImageProviderHealthService.check()
    assert hf_health.provider == "huggingface"
    assert hf_health.available is True

    # Explicitly re-enabling NVIDIA_NIM_ENABLED=true restores NvidiaNimImageProvider.
    monkeypatch.setenv("IMAGE_PROVIDER", "nvidia_nim")
    monkeypatch.setenv("NVIDIA_NIM_ENABLED", "true")

    health_ready = ImageProviderHealthService.check()
    assert health_ready.provider == "nvidia_nim"
    assert health_ready.configured is True
    assert health_ready.available is True

    nim_provider = ImageProviderFactory.create()
    assert isinstance(nim_provider, NvidiaNimImageProvider)
    assert nim_provider.style == "indian_storybook"

    # Also verify "nvidia" alias resolves cleanly.
    monkeypatch.setenv("IMAGE_PROVIDER", "nvidia")
    assert isinstance(ImageProviderFactory.create(), NvidiaNimImageProvider)

    checkpoint = AssetCheckpointService(root_dir=tmp_path / "checkpoints")
    asset = _make_asset(width=256, height=256, aspect_ratio="1:1")

    storybook = StorybookImageProvider(output_dir=tmp_path / "sb")
    sb_res = MediaAssetPipeline(
        image_provider=storybook,
        checkpoint_service=checkpoint,
        production_id="prod_nim_switch",
    ).process([asset])
    assert sb_res.success is True

    sample_b64 = _b64_png(256, 256)
    with patch(
        "app.services.nvidia_nim_image_provider.httpx.post",
        return_value=SimpleNamespace(
            status_code=200,
            json=lambda: {"image": sample_b64},
        ),
    ) as mock_post:
        nim_res = MediaAssetPipeline(
            image_provider=nim_provider,
            checkpoint_service=checkpoint,
            production_id="prod_nim_switch",
        ).process([asset])

    assert nim_res.success is True
    assert mock_post.call_count == 1
    assert nim_res.assets[0].path != sb_res.assets[0].path
