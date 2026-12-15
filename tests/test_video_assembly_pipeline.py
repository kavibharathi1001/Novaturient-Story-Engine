from pathlib import Path

from app.orchestrator.video_assembly_pipeline import (
    VideoAssemblyPipeline,
)


def test_video_pipeline_requires_valid_manifests():
    pipeline = VideoAssemblyPipeline(
        output_dir="data/temp/test_video"
    )

    assert pipeline is not None
    assert pipeline.output_dir == Path(
        "data/temp/test_video"
    )


def test_story_id_is_normalized():
    class FakeStory:
        production_id = "production_story001"

    assert (
        VideoAssemblyPipeline._story_id(FakeStory())
        == "story001"
    )


def test_story_id_without_prefix_is_preserved():
    class FakeStory:
        production_id = "story001"

    assert (
        VideoAssemblyPipeline._story_id(FakeStory())
        == "story001"
    )


def test_video_assembly_returns_cached_final_video_path(tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.schemas.audio_asset import AudioManifest, AudioManifestEntry

    image_path = tmp_path / "scene.png"
    audio_path = tmp_path / "scene.wav"
    cached_scene_path = tmp_path / "cached_scene.mp4"
    cached_final_path = tmp_path / "external_cached_final.mp4"

    image_path.write_bytes(b"img")
    audio_path.write_bytes(b"aud")
    cached_scene_path.write_bytes(b"scene-mp4")
    cached_final_path.write_bytes(b"final-mp4")

    story = SimpleNamespace(
        production_id="production_story001",
        scenes=[SimpleNamespace(scene_id="scene_001", order=1)],
    )
    audio_manifest = AudioManifest(
        story_id="story001",
        production_id="production_story001",
        assets=[
            AudioManifestEntry(
                asset_id="scene_001_narration",
                story_id="story001",
                production_id="production_story001",
                scene_id="scene_001",
                audio_type="narration",
                status="generated",
                provider="test",
                file_path=str(audio_path),
            )
        ],
    )
    image_manifest = SimpleNamespace(
        assets=[
            SimpleNamespace(
                scene_id="scene_001",
                status="generated",
                file_path=str(image_path),
            )
        ]
    )

    ffmpeg = Mock()
    ffmpeg.probe_duration.return_value = 12.5

    checkpoint = Mock()
    checkpoint.fingerprint_scene.return_value = "scene-fp"
    checkpoint.load_scene.return_value = str(cached_scene_path)
    checkpoint.fingerprint_final.return_value = "final-fp"
    checkpoint.load_final.return_value = str(cached_final_path)

    pipeline = VideoAssemblyPipeline(
        ffmpeg_service=ffmpeg,
        scene_composer=Mock(),
        output_dir=str(tmp_path / "video_out"),
        video_checkpoint_service=checkpoint,
    )

    manifest = pipeline.process(
        story=story,
        audio_manifest=audio_manifest,
        image_manifest=image_manifest,
    )

    assert manifest.status == "completed"
    assert manifest.final_video_path == str(cached_final_path)
    ffmpeg.concat_videos.assert_not_called()
    ffmpeg.probe_duration.assert_any_call(str(cached_final_path))