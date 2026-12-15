from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from app.orchestrator.video_assembly_pipeline import VideoAssemblyPipeline
from app.schemas.audio_asset import AudioManifest, AudioManifestEntry
from app.services.ffmpeg_service import FFmpegService
from app.services.video_checkpoint_service import VideoCheckpointService


def test_map_transition_name_and_xfade_filter_offsets():
    assert FFmpegService.map_transition_name("dissolve") == "dissolve"
    assert FFmpegService.map_transition_name("soft wipe") == "wipeleft"
    assert FFmpegService.map_transition_name("slide right") == "slideleft"
    assert FFmpegService.map_transition_name("fade in") == "fade"
    assert FFmpegService.map_transition_name(None) == "fade"

    # 3 scenes: durations [10.0, 12.0, 8.0], transition_duration = 0.5
    # offset 1 = 10.0 - 0.5 = 9.500; cumulative = 21.5
    # offset 2 = 21.5 - 0.5 = 21.000
    filter_complex, v_out, a_out = FFmpegService.build_xfade_filter_complex(
        durations=[10.0, 12.0, 8.0],
        transitions=["dissolve", "wipe"],
        transition_duration=0.5,
    )

    assert v_out == "[vout]"
    assert a_out == "[aout]"
    assert (
        "[0:v][1:v]xfade=transition=dissolve:duration=0.500:offset=9.500[vx1]"
        in filter_complex
    )
    assert (
        "[vx1][2:v]xfade=transition=wipeleft:duration=0.500:offset=21.000[vout]"
        in filter_complex
    )
    assert "[0:a][1:a]acrossfade=d=0.500[ax1]" in filter_complex
    assert "[ax1][2:a]acrossfade=d=0.500[aout]" in filter_complex


def test_concat_videos_with_xfade_falls_back_for_short_clips(tmp_path):
    clip1 = tmp_path / "c1.mp4"
    clip2 = tmp_path / "c2.mp4"
    out = tmp_path / "final.mp4"
    clip1.write_bytes(b"mp4-1")
    clip2.write_bytes(b"mp4-2")

    ffmpeg = FFmpegService.__new__(FFmpegService)
    ffmpeg.ffmpeg = "ffmpeg"
    ffmpeg.ffprobe = "ffprobe"

    fallback_calls = []

    def fake_concat(paths, output_path):
        fallback_calls.append((paths, output_path))
        Path(output_path).write_bytes(b"fallback-concat")
        return str(output_path)

    ffmpeg.concat_videos = fake_concat
    ffmpeg.run = Mock()

    # Clip 2 duration 0.8s < 2 * 0.5s -> must fall back to concat_videos.
    res = ffmpeg.concat_videos_with_xfade(
        video_paths=[clip1, clip2],
        durations=[10.0, 0.8],
        transitions=["fade"],
        output_path=out,
        transition_duration=0.5,
    )

    assert res == out
    assert len(fallback_calls) == 1
    ffmpeg.run.assert_not_called()


def test_mix_scene_audio_passthrough_and_multitrack_filtergraph(tmp_path):
    narration = tmp_path / "narr.wav"
    dialogue = tmp_path / "dial.wav"
    bgm = tmp_path / "gentle.mp3"
    out = tmp_path / "mixed.wav"
    narration.write_bytes(b"narr")
    dialogue.write_bytes(b"dial")
    bgm.write_bytes(b"bgm")

    ffmpeg = FFmpegService.__new__(FFmpegService)
    ffmpeg.ffmpeg = "ffmpeg"
    ffmpeg.ffprobe = "ffprobe"
    seen_args = []

    def fake_run(args, *, check=True):
        seen_args.append(args)
        out.write_bytes(b"mixed-wav")

    ffmpeg.run = fake_run

    # Passthrough when no dialogue and no BGM.
    direct = ffmpeg.mix_scene_audio(
        narration_path=narration,
        dialogue_paths=[],
        background_music_path=None,
        output_path=out,
    )
    assert direct == narration
    assert seen_args == []

    # Full multi-track mix with dialogue + ducked BGM.
    mixed = ffmpeg.mix_scene_audio(
        narration_path=narration,
        dialogue_paths=[dialogue],
        background_music_path=bgm,
        output_path=out,
        music_volume=0.14,
    )
    assert mixed == out
    assert len(seen_args) == 1
    cmd = seen_args[0]
    assert "-stream_loop" in cmd
    fc_idx = cmd.index("-filter_complex") + 1
    fc = cmd[fc_idx]
    assert "concat=n=2:v=0:a=1[speech_raw]" in fc
    assert "volume=0.140[bgm]" in fc
    assert "sidechaincompress=" in fc
    assert "amix=inputs=2:duration=first" in fc
    assert "loudnorm=" in fc


def test_video_assembly_pipeline_uses_dialogue_bgm_and_xfade(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEO_TRANSITION_STYLE", "xfade")
    monkeypatch.setenv("VIDEO_TRANSITION_DURATION", "0.5")

    bgm_dir = tmp_path / "bgm"
    bgm_dir.mkdir()
    (bgm_dir / "gentle.mp3").write_bytes(b"gentle-bgm")
    monkeypatch.setenv("BACKGROUND_MUSIC_DIR", str(bgm_dir))

    img = tmp_path / "scene.png"
    narr = tmp_path / "narr.wav"
    dial = tmp_path / "dial.wav"
    img.write_bytes(b"png")
    narr.write_bytes(b"narr")
    dial.write_bytes(b"dial")

    scenes = [
        SimpleNamespace(
            scene_id=f"scene_{i:03d}",
            order=i,
            camera_direction="zoom in",
            visual_description="garden",
            transition="dissolve",
            music_mood="gentle",
        )
        for i in range(1, 3)
    ]
    story = SimpleNamespace(production_id="production_mix_xfade", scenes=scenes)

    audio_manifest = AudioManifest(
        story_id="mix_xfade",
        production_id="production_mix_xfade",
        assets=[
            AudioManifestEntry(
                asset_id="scene_001_narration",
                story_id="mix_xfade",
                production_id="production_mix_xfade",
                scene_id="scene_001",
                audio_type="narration",
                status="generated",
                provider="mock",
                file_path=str(narr),
            ),
            AudioManifestEntry(
                asset_id="scene_001_dialogue_1",
                story_id="mix_xfade",
                production_id="production_mix_xfade",
                scene_id="scene_001",
                audio_type="dialogue",
                status="generated",
                provider="mock",
                file_path=str(dial),
            ),
            AudioManifestEntry(
                asset_id="scene_002_narration",
                story_id="mix_xfade",
                production_id="production_mix_xfade",
                scene_id="scene_002",
                audio_type="narration",
                status="generated",
                provider="mock",
                file_path=str(narr),
            ),
        ],
    )
    image_manifest = SimpleNamespace(
        assets=[
            SimpleNamespace(scene_id="scene_001", status="generated", file_path=str(img)),
            SimpleNamespace(scene_id="scene_002", status="generated", file_path=str(img)),
        ]
    )

    ffmpeg = Mock(spec=FFmpegService)
    ffmpeg.probe_duration.return_value = 6.0

    mix_calls = []

    def fake_mix(**kwargs):
        mix_calls.append(
            (
                kwargs["output_path"].stem,
                len(kwargs["dialogue_paths"]),
                kwargs["background_music_path"].name if kwargs["background_music_path"] else None,
            )
        )
        kwargs["output_path"].parent.mkdir(parents=True, exist_ok=True)
        kwargs["output_path"].write_bytes(b"mixed")
        return kwargs["output_path"]

    ffmpeg.mix_scene_audio.side_effect = fake_mix

    xfade_calls = []

    def fake_xfade(**kwargs):
        xfade_calls.append(kwargs)
        kwargs["output_path"].parent.mkdir(parents=True, exist_ok=True)
        kwargs["output_path"].write_bytes(b"xfade-final")
        return kwargs["output_path"]

    ffmpeg.concat_videos_with_xfade.side_effect = fake_xfade

    composer = Mock()
    composer.animation_provider = SimpleNamespace(provider_name="static")

    def fake_compose(**kwargs):
        out = Path(kwargs["output_path"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"scene-mp4")
        return str(out)

    composer.compose.side_effect = fake_compose

    checkpoint = VideoCheckpointService(root_dir=tmp_path / "vckpt", ffprobe_path="ffprobe")
    checkpoint.validate_video = lambda path: True

    pipeline = VideoAssemblyPipeline(
        ffmpeg_service=ffmpeg,
        scene_composer=composer,
        output_dir=str(tmp_path / "vout"),
        video_checkpoint_service=checkpoint,
    )

    manifest = pipeline.process(story, audio_manifest, image_manifest)
    assert manifest.status == "completed"
    assert mix_calls == [
        ("scene_001_mixed", 1, "gentle.mp3"),
        ("scene_002_mixed", 0, "gentle.mp3"),
    ]
    assert len(xfade_calls) == 1
    assert xfade_calls[0]["transitions"] == ["dissolve"]
    assert xfade_calls[0]["transition_duration"] == 0.5
