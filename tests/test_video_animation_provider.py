from types import SimpleNamespace
from unittest.mock import Mock

import httpx

from app.services.animation_provider_factory import AnimationProviderFactory
from app.services.ffmpeg_service import FFmpegService
from app.services.video_animation_provider import (
    ColabWanAnimationProvider,
    FFmpegMotionAnimationProvider,
    StaticVideoAnimationProvider,
)


def test_zoompan_filter_expressions_by_camera_direction():
    f_zoom_in = FFmpegService.build_zoompan_filter(
        "Slow zoom in close up",
        duration_seconds=4.0,
        fps=24,
    )
    assert "zoompan=z='min(zoom+0.0012,1.18)'" in f_zoom_in
    assert ":d=96:s=1920x1080:fps=24" in f_zoom_in

    f_zoom_out = FFmpegService.build_zoompan_filter(
        "Wide establishing zoom out",
        duration_seconds=5.0,
        fps=24,
    )
    assert "if(lte(zoom,1.0),1.18,max(1.0,zoom-0.0012))" in f_zoom_out

    f_pan_left = FFmpegService.build_zoompan_filter(
        "Smooth pan left across village",
        duration_seconds=2.0,
        fps=24,
    )
    assert "max(0,(iw-iw/zoom)*(1-on/48))" in f_pan_left

    f_pan_right = FFmpegService.build_zoompan_filter(
        "Pan right to river",
        duration_seconds=2.0,
        fps=24,
    )
    assert "min(iw-iw/zoom,(iw-iw/zoom)*(on/48))" in f_pan_right

    f_default = FFmpegService.build_zoompan_filter(
        "Medium eye-level shot",
        duration_seconds=3.0,
        fps=24,
    )
    assert "min(zoom+0.0008,1.12)" in f_default


def test_ffmpeg_motion_provider_invokes_image_with_motion_and_audio(tmp_path):
    img = tmp_path / "scene.png"
    aud = tmp_path / "scene.wav"
    out = tmp_path / "scene_001.mp4"
    img.write_bytes(b"png")
    aud.write_bytes(b"wav")

    ffmpeg = Mock(spec=FFmpegService)
    ffmpeg.image_with_motion_and_audio.return_value = str(out)

    provider = FFmpegMotionAnimationProvider(ffmpeg_service=ffmpeg)
    result = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=out,
        duration_seconds=10.0,
        camera_direction="pan right",
        prompt="village river",
        is_hero_scene=True,
    )

    assert result == out
    ffmpeg.image_with_motion_and_audio.assert_called_once_with(
        image_path=img,
        audio_path=aud,
        output_path=out,
        camera_direction="pan right",
        duration_seconds=10.0,
        width=1920,
        height=1080,
        fps=24,
    )


def test_colab_wan_drive_queue_and_fallback_behavior(tmp_path):
    img = tmp_path / "scene.png"
    aud = tmp_path / "scene.wav"
    img.write_bytes(b"png")
    aud.write_bytes(b"wav")

    queue_dir = tmp_path / "drive_queue"
    fallback_calls = []

    class FakeFallback:
        provider_name = "ffmpeg_motion"

        def animate_scene(self, **kwargs):
            fallback_calls.append(kwargs["output_path"].name)
            kwargs["output_path"].write_bytes(b"fallback-mp4")
            return kwargs["output_path"]

    provider = ColabWanAnimationProvider(
        fallback_provider=FakeFallback(),
        queue_dir=queue_dir,
        ffmpeg_service=Mock(),
    )

    # 1. Non-hero scene always uses FFmpeg fallback without touching queue.
    non_hero_out = tmp_path / "scene_002.mp4"
    res_non_hero = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=non_hero_out,
        duration_seconds=8.0,
        is_hero_scene=False,
    )
    assert res_non_hero.read_bytes() == b"fallback-mp4"
    assert fallback_calls == ["scene_002.mp4"]
    assert not (queue_dir / "animation_queue.json").exists()

    # 2. Hero scene when queue MP4 is not yet ready queues entry and falls back cleanly.
    hero_out = tmp_path / "scene_001.mp4"
    res_queued = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=hero_out,
        duration_seconds=10.0,
        camera_direction="zoom in",
        prompt="hero opening",
        is_hero_scene=True,
    )
    assert res_queued.read_bytes() == b"fallback-mp4"
    assert (queue_dir / "animation_queue.json").is_file()
    assert "scene_001" in (queue_dir / "animation_queue.json").read_text(encoding="utf-8")

    # 3. Once Colab writes scene_001.mp4 into queue_dir, hero scene uses it directly.
    (queue_dir / "scene_001.mp4").write_bytes(b"colab-wan-hero-mp4")
    hero_out_2 = tmp_path / "out2" / "scene_001.mp4"
    res_hero = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=hero_out_2,
        duration_seconds=10.0,
        is_hero_scene=True,
    )
    assert res_hero.read_bytes() == b"colab-wan-hero-mp4"


def test_colab_wan_http_tunnel_and_offline_fallback(tmp_path, monkeypatch):
    img = tmp_path / "scene.png"
    aud = tmp_path / "scene.wav"
    img.write_bytes(b"png")
    aud.write_bytes(b"wav")

    fallback_calls = []

    class FakeFallback:
        provider_name = "ffmpeg_motion"

        def animate_scene(self, **kwargs):
            fallback_calls.append(kwargs["output_path"].name)
            kwargs["output_path"].write_bytes(b"fallback-mp4")
            return kwargs["output_path"]

    # Case A: HTTP tunnel succeeds with X-API-Key header.
    seen_requests = []

    class FakeClientSuccess:
        def __init__(self, timeout=30.0):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            seen_requests.append((url, headers, json["scene_id"]))
            return SimpleNamespace(status_code=200, content=b"wan-http-mp4")

    monkeypatch.setattr(httpx, "Client", FakeClientSuccess)

    provider = ColabWanAnimationProvider(
        fallback_provider=FakeFallback(),
        colab_url="https://colab.example.trycloudflare.com",
        api_key="secret-test-key",
        ffmpeg_service=Mock(),
    )

    out_ok = tmp_path / "scene_001.mp4"
    res_ok = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=out_ok,
        duration_seconds=5.0,
        is_hero_scene=True,
    )
    assert res_ok.read_bytes() == b"wan-http-mp4"
    assert seen_requests == [
        (
            "https://colab.example.trycloudflare.com/animate",
            {"X-API-Key": "secret-test-key"},
            "scene_001",
        )
    ]

    # Case B: HTTP tunnel offline raises ConnectError -> falls back cleanly.
    class FakeClientOffline:
        def __init__(self, timeout=30.0):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            raise httpx.ConnectError("Tunnel offline")

    monkeypatch.setattr(httpx, "Client", FakeClientOffline)

    out_fb = tmp_path / "scene_018.mp4"
    res_fb = provider.animate_scene(
        image_path=img,
        audio_path=aud,
        output_path=out_fb,
        duration_seconds=5.0,
        is_hero_scene=True,
    )
    assert res_fb.read_bytes() == b"fallback-mp4"
    assert fallback_calls == ["scene_018.mp4"]


def test_animation_provider_factory_selects_configured_provider(monkeypatch):
    fake_ffmpeg = Mock(spec=FFmpegService)

    monkeypatch.setenv("ANIMATION_PROVIDER", "static")
    assert isinstance(
        AnimationProviderFactory.create(ffmpeg_service=fake_ffmpeg),
        StaticVideoAnimationProvider,
    )

    monkeypatch.setenv("ANIMATION_PROVIDER", "ffmpeg_motion")
    assert isinstance(
        AnimationProviderFactory.create(ffmpeg_service=fake_ffmpeg),
        FFmpegMotionAnimationProvider,
    )

    monkeypatch.setenv("ANIMATION_PROVIDER", "colab_wan")
    monkeypatch.setenv("COLAB_WAN_URL", "https://colab.example.com")
    created = AnimationProviderFactory.create(ffmpeg_service=fake_ffmpeg)
    assert isinstance(created, ColabWanAnimationProvider)
    assert created.colab_url == "https://colab.example.com"


def test_video_assembly_pipeline_routes_hero_scenes_and_provider_checkpoint(tmp_path):
    from app.orchestrator.video_assembly_pipeline import VideoAssemblyPipeline
    from app.schemas.audio_asset import AudioManifest, AudioManifestEntry
    from app.services.video_checkpoint_service import VideoCheckpointService
    from app.services.video_scene_composer import VideoSceneComposer

    img = tmp_path / "scene.png"
    aud = tmp_path / "scene.wav"
    img.write_bytes(b"png")
    aud.write_bytes(b"wav")

    scenes = [
        SimpleNamespace(
            scene_id=f"scene_{i:03d}",
            order=i,
            camera_direction="zoom in" if i == 1 else "pan left",
            visual_description=f"desc {i}",
        )
        for i in range(1, 6)
    ]
    story = SimpleNamespace(production_id="production_hero", scenes=scenes)
    audio_manifest = AudioManifest(
        story_id="hero",
        production_id="production_hero",
        assets=[
            AudioManifestEntry(
                asset_id=f"scene_{i:03d}_narration",
                story_id="hero",
                production_id="production_hero",
                scene_id=f"scene_{i:03d}",
                audio_type="narration",
                status="generated",
                provider="mock",
                file_path=str(aud),
            )
            for i in range(1, 6)
        ],
    )
    image_manifest = SimpleNamespace(
        assets=[
            SimpleNamespace(
                scene_id=f"scene_{i:03d}",
                status="generated",
                file_path=str(img),
            )
            for i in range(1, 6)
        ]
    )

    hero_flags = []

    class RecordingAnimationProvider:
        provider_name = "ffmpeg_motion"

        def animate_scene(self, **kwargs):
            hero_flags.append((kwargs["output_path"].stem, kwargs["is_hero_scene"]))
            out = kwargs["output_path"]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"mp4")
            return out

    ffmpeg = Mock(spec=FFmpegService)
    ffmpeg.probe_duration.return_value = 5.0
    ffmpeg.concat_videos.side_effect = lambda paths, out: (
        out.parent.mkdir(parents=True, exist_ok=True),
        out.write_bytes(b"final-mp4"),
    )

    checkpoint = VideoCheckpointService(root_dir=tmp_path / "vckpt")
    checkpoint.validate_video = lambda path: True

    composer = VideoSceneComposer(
        ffmpeg_service=ffmpeg,
        animation_provider=RecordingAnimationProvider(),
    )
    pipeline = VideoAssemblyPipeline(
        ffmpeg_service=ffmpeg,
        scene_composer=composer,
        output_dir=str(tmp_path / "vout"),
        video_checkpoint_service=checkpoint,
    )

    manifest = pipeline.process(story, audio_manifest, image_manifest)
    assert manifest.status == "completed"
    # For 5 scenes (indices 0..4), hero indices are 0 (scene_001), 2 (scene_003), 4 (scene_005).
    assert hero_flags == [
        ("scene_001", True),
        ("scene_002", False),
        ("scene_003", True),
        ("scene_004", False),
        ("scene_005", True),
    ]
