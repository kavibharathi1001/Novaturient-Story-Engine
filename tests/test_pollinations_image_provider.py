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
from app.services.pollinations_image_provider import (
    CARTOON_STYLE_PRESETS,
    PollinationsImageProvider,
)
from app.services.storybook_image_provider import StorybookImageProvider
from app.settings import Settings


@pytest.fixture(autouse=True)
def isolate_pollinations_env(monkeypatch):
    for key in (
        "IMAGE_PROVIDER",
        "IMAGE_OUTPUT_DIR",
        "POLLINATIONS_API_KEY",
        "POLLINATIONS_BASE_URL",
        "POLLINATIONS_MODEL",
        "CARTOON_STYLE_PRESET",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setattr(
        Settings,
        "model_config",
        {**Settings.model_config, "env_file": None},
    )


def _tiny_png_bytes(width: int = 32, height: int = 18) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(240, 200, 140)).save(buf, format="PNG")
    return buf.getvalue()


def _make_asset(
    *,
    asset_id: str = "asset_scene_001",
    scene_id: str = "scene_001",
    width: int = 1080,
    height: int = 1920,
    aspect_ratio: str = "9:16",
) -> SceneAssetSpec:
    return SceneAssetSpec(
        asset_id=asset_id,
        scene_id=scene_id,
        asset_type="image",
        prompt="Grandmother watering jasmine plants in a sunlit Tamil courtyard.",
        character_ids=["paati"],
        width=width,
        height=height,
        aspect_ratio=aspect_ratio,
        visual_style="Warm South Indian storybook",
        consistency_required=True,
    )


def test_pollinations_generates_png_with_auth_seed_style_and_resize(tmp_path):
    provider = PollinationsImageProvider(
        api_key="test-pollinations-key",
        base_url="https://gen.pollinations.ai",
        model="black-forest-labs/flux.1-schnell",
        style="ghibli_2d",
        output_dir=str(tmp_path),
    )
    asset = _make_asset(width=1080, height=1920, aspect_ratio="9:16")

    captured = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        return SimpleNamespace(
            status_code=200,
            content=_tiny_png_bytes(768, 1344),
        )

    with patch("app.services.pollinations_image_provider.httpx.get", side_effect=fake_get):
        result_path = provider.generate(asset)

    out_path = Path(result_path)
    assert out_path.is_file()
    with Image.open(out_path) as img:
        assert img.format == "PNG"
        assert img.size == (1080, 1920)

    assert captured["url"].startswith("https://gen.pollinations.ai/image/")
    assert captured["headers"] == {"Authorization": "Bearer test-pollinations-key"}
    assert captured["params"]["model"] == "black-forest-labs/flux.1-schnell"
    assert captured["params"]["width"] == 768
    assert captured["params"]["height"] == 1344
    assert isinstance(captured["params"]["seed"], int)
    assert captured["params"]["seed"] == provider._deterministic_seed(asset)
    assert provider.SHORT_STYLE_TAGS["ghibli_2d"] in provider._styled_prompt(asset)


def test_pollinations_missing_api_key_and_429_retry(tmp_path):
    with pytest.raises(ValueError, match="POLLINATIONS_API_KEY is required"):
        PollinationsImageProvider(api_key="", output_dir=str(tmp_path))

    sleeps = []
    provider = PollinationsImageProvider(
        api_key="secret-pollinations-token",
        style="pixar_3d",
        output_dir=str(tmp_path),
        max_retries=3,
        retry_wait=1.5,
        sleeper=sleeps.append,
    )
    asset = _make_asset(width=1920, height=1080, aspect_ratio="16:9")

    responses = [
        SimpleNamespace(status_code=429, content=b""),
        SimpleNamespace(status_code=503, content=b""),
        SimpleNamespace(status_code=200, content=_tiny_png_bytes(64, 36)),
    ]

    with patch(
        "app.services.pollinations_image_provider.httpx.get",
        side_effect=responses,
    ) as mock_get:
        out = provider.generate(asset)

    assert Path(out).is_file()
    with Image.open(out) as img:
        assert img.size == (1920, 1080)
    assert mock_get.call_count == 3
    assert sleeps == [1.5, 3.0]
    assert mock_get.call_args.kwargs["params"]["width"] == 1024
    assert mock_get.call_args.kwargs["params"]["height"] == 576


def test_pollinations_never_leaks_api_key_in_error(tmp_path):
    provider = PollinationsImageProvider(
        api_key="super-secret-xyz-999",
        output_dir=str(tmp_path),
        max_retries=1,
    )
    with patch(
        "app.services.pollinations_image_provider.httpx.get",
        return_value=SimpleNamespace(status_code=403, content=b"forbidden"),
    ):
        with pytest.raises(RuntimeError) as exc_info:
            provider.generate(_make_asset())
    assert "super-secret-xyz-999" not in str(exc_info.value)


def test_factory_health_and_checkpoint_invalidation_when_switching_to_pollinations(
    monkeypatch, tmp_path
):
    # Without API key, health reports configured=False, available=False.
    monkeypatch.setenv("IMAGE_PROVIDER", "pollinations")
    monkeypatch.setenv("IMAGE_OUTPUT_DIR", str(tmp_path / "out"))

    health_unconfigured = ImageProviderHealthService.check()
    assert health_unconfigured.provider == "pollinations"
    assert health_unconfigured.configured is False
    assert health_unconfigured.available is False

    # With API key, factory & health succeed and checkpoint isolates storybook -> pollinations.
    monkeypatch.setenv("POLLINATIONS_API_KEY", "test-key-123")
    monkeypatch.setenv("CARTOON_STYLE_PRESET", "indian_storybook")

    health_ready = ImageProviderHealthService.check()
    assert health_ready.provider == "pollinations"
    assert health_ready.configured is True
    assert health_ready.available is True

    pollinations_provider = ImageProviderFactory.create()
    assert isinstance(pollinations_provider, PollinationsImageProvider)
    assert pollinations_provider.style == "indian_storybook"

    checkpoint = AssetCheckpointService(root_dir=tmp_path / "checkpoints")
    asset = _make_asset(width=256, height=256, aspect_ratio="1:1")

    storybook = StorybookImageProvider(output_dir=tmp_path / "sb")
    sb_pipeline = MediaAssetPipeline(
        image_provider=storybook,
        checkpoint_service=checkpoint,
        production_id="prod_switch_001",
    )
    sb_res = sb_pipeline.process([asset])
    assert sb_res.success is True

    with patch(
        "app.services.pollinations_image_provider.httpx.get",
        return_value=SimpleNamespace(status_code=200, content=_tiny_png_bytes(256, 256)),
    ) as mock_get:
        pol_pipeline = MediaAssetPipeline(
            image_provider=pollinations_provider,
            checkpoint_service=checkpoint,
            production_id="prod_switch_001",
        )
        pol_res = pol_pipeline.process([asset])

    assert pol_res.success is True
    assert mock_get.call_count == 1
    assert pol_res.assets[0].path != sb_res.assets[0].path


def test_pollinations_generates_distinct_seeds_and_framings_across_scenes(tmp_path):
    provider = PollinationsImageProvider(
        api_key="test-key",
        style="ghibli_2d",
        output_dir=str(tmp_path),
    )
    s1 = _make_asset(asset_id="asset_scene_001", scene_id="scene_001")
    s2 = _make_asset(asset_id="asset_scene_002", scene_id="scene_002")

    assert provider._deterministic_seed(s1) != provider._deterministic_seed(s2)
    for sid in ("scene_001", "scene_002", "scene_003", "scene_004", "scene_005", "scene_006"):
        seed = provider._deterministic_seed(_make_asset(asset_id=f"asset_{sid}", scene_id=sid))
        assert 0 <= seed <= 2_147_483_647
    assert "wide establishing shot" in provider._styled_prompt(s1)
    assert "medium action shot" in provider._styled_prompt(s2)


def test_pollinations_sanitizes_long_prompt_and_includes_error_body(tmp_path):
    provider = PollinationsImageProvider(
        api_key=" 'test-key-quoted' ",
        style="ghibli_2d",
        output_dir=str(tmp_path),
        max_retries=1,
    )
    assert provider.api_key == "test-key-quoted"

    dirty_prompt = (
        "1. NARRATIVE CONTEXT: Scene in village/forest? #bright %sun\n"
        "2. CHARACTER IDENTITY LOCK: Grandmother in green/gold saree\n"
        + ("Warm sunlit courtyard with flowers. " * 40)
    )
    asset = _make_asset(width=256, height=256, aspect_ratio="1:1").model_copy(
        update={"prompt": dirty_prompt}
    )

    captured = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        return SimpleNamespace(status_code=200, content=_tiny_png_bytes(256, 256))

    with patch("app.services.pollinations_image_provider.httpx.get", side_effect=fake_get):
        provider.generate(asset)

    path_segment = captured["url"].split("/image/", 1)[1]
    assert "/" not in path_segment
    assert "?" not in path_segment
    assert "#" not in path_segment
    assert "\n" not in path_segment
    assert len(provider._styled_prompt(asset)) <= 420
    assert captured["headers"] == {"Authorization": "Bearer test-key-quoted"}

    with patch(
        "app.services.pollinations_image_provider.httpx.get",
        return_value=SimpleNamespace(
            status_code=400,
            text="Bad prompt parameter",
            content=b"Bad prompt parameter",
        ),
    ):
        with pytest.raises(RuntimeError, match="Bad prompt parameter"):
            provider.generate(asset)


def test_pollinations_scene_first_prompt_preserves_distinct_scene_actions(tmp_path):
    provider = PollinationsImageProvider(
        api_key="pk_test_secret",
        style="ghibli_2d",
        output_dir=tmp_path,
    )
    boilerplate = "2. CHARACTER IDENTITY LOCK: " + ("long character description " * 30)
    asset_1 = SceneAssetSpec(
        asset_id="asset_scene_001",
        scene_id="scene_001",
        asset_type="image",
        character_ids=["C1"],
        aspect_ratio="9:16",
        visual_style="ghibli_2d",
        prompt=(
            f"1. NARRATIVE CONTEXT: Opening\n{boilerplate}\n"
            "4. CINEMATIC VISUAL FRAMING:\n"
            "Location: Sunlit village courtyard\n"
            "Camera: Wide establishing shot\n"
            "Visual Description: Boy feeds a dancing peacock near a banyan tree\n"
            "Actions: Kneeling with grain bowl\n"
            "Clothing: Sky-blue shirt and brown shorts"
        ),
        width=1080,
        height=1920,
    )
    asset_4 = SceneAssetSpec(
        asset_id="asset_scene_004",
        scene_id="scene_004",
        asset_type="image",
        character_ids=["C1"],
        aspect_ratio="9:16",
        visual_style="ghibli_2d",
        prompt=(
            f"1. NARRATIVE CONTEXT: Climax\n{boilerplate}\n"
            "4. CINEMATIC VISUAL FRAMING:\n"
            "Location: Rainy forest riverbank\n"
            "Camera: Low-angle dramatic close-up\n"
            "Visual Description: Peacock spreads glowing feathers to shelter the boy\n"
            "Actions: Shielding from heavy rain\n"
            "Clothing: Sky-blue shirt and brown shorts"
        ),
        width=1080,
        height=1920,
    )

    p1 = provider._styled_prompt(asset_1)
    p4 = provider._styled_prompt(asset_4)

    assert len(p1) <= 480
    assert len(p4) <= 480
    assert p1 != p4
    assert "Sunlit village courtyard" in p1
    assert "Wide establishing shot" in p1
    assert "dancing peacock" in p1
    assert "Rainy forest riverbank" in p4
    assert "Low-angle dramatic close-up" in p4
    assert "glowing feathers" in p4
    assert "vertical 9:16 framing" in p1
