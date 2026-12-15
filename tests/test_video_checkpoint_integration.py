from pathlib import Path
from unittest.mock import Mock

import pytest

from app.orchestrator.video_assembly_pipeline import (
    VideoAssemblyPipeline,
)
from app.schemas.audio_asset import (
    AudioManifest,
    AudioManifestEntry,
)
from app.schemas.production_story import ProductionStory
from app.schemas.video_manifest import VideoManifest
from app.services.video_checkpoint_service import (
    VideoCheckpointService,
)


@pytest.fixture
def video_environment(tmp_path):
    image_path = tmp_path / "scene.png"
    audio_path = tmp_path / "scene.wav"

    image_path.write_bytes(b"image-original")
    audio_path.write_bytes(b"audio-original")

    story = Mock(spec=ProductionStory)
    story.production_id = "production_test"
    story.scenes = [
        Mock(
            scene_id="scene_001",
            order=1,
        )
    ]

    audio_manifest = AudioManifest(
        story_id="test",
        production_id="production_test",
        assets=[
            AudioManifestEntry(
                asset_id="scene_001_narration",
                story_id="test",
                production_id="production_test",
                scene_id="scene_001",
                audio_type="narration",
                status="generated",
                provider="test",
                file_path=str(audio_path),
            )
        ],
    )

    image_manifest = Mock()
    image_manifest.assets = [
        Mock(
            scene_id="scene_001",
            status="generated",
            file_path=str(image_path),
        )
    ]

    composer = Mock()

    def compose(**kwargs):
        output = Path(kwargs["output_path"])
        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        image_content = Path(
            kwargs["image_path"]
        ).read_bytes()

        audio_content = Path(
            kwargs["audio_path"]
        ).read_bytes()

        output.write_bytes(
            b"generated-video:"
            + image_content
            + b":"
            + audio_content
        )

        return str(output)

    composer.compose.side_effect = compose

    ffmpeg = Mock()
    ffmpeg.probe_duration.return_value = 5.0

    def concat(video_paths, output_path):
        output_path = Path(output_path)
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        output_path.write_bytes(b"final-video")

    ffmpeg.concat_videos.side_effect = concat

    checkpoint_service = VideoCheckpointService(
        root_dir=tmp_path / "video_checkpoints"
    )

    # Fake only the media validation.
    # The real fingerprint and checkpoint operations remain active.
    checkpoint_service.validate_video = (
        lambda path: (
            Path(path).is_file()
            and (
                Path(path).read_bytes().startswith(
                    b"generated-video:"
                )
                or Path(path).read_bytes() == b"final-video"
            )
        )
    )

    pipeline = VideoAssemblyPipeline(
        ffmpeg_service=ffmpeg,
        scene_composer=composer,
        output_dir=str(tmp_path / "video_output"),
        video_checkpoint_service=checkpoint_service,
        transition_style="cut",
    )

    return {
        "pipeline": pipeline,
        "story": story,
        "audio_manifest": audio_manifest,
        "image_manifest": image_manifest,
        "composer": composer,
        "ffmpeg": ffmpeg,
        "checkpoint": checkpoint_service,
        "image_path": image_path,
        "audio_path": audio_path,
    }


def run_pipeline(environment):
    return environment["pipeline"].process(
        environment["story"],
        environment["audio_manifest"],
        environment["image_manifest"],
    )


def test_first_run_generates_and_checkpoints_scene(video_environment):
    env = video_environment

    result = run_pipeline(env)

    assert isinstance(result, VideoManifest)
    assert result.status == "completed"
    assert env["composer"].compose.call_count == 1

    checkpoint = env["checkpoint"].load_scene(
        production_id="production_test",
        scene_id="scene_001",
        fingerprint=env["checkpoint"].fingerprint_scene(
            image_path=env["image_path"],
            audio_path=env["audio_path"],
            settings=env["pipeline"].RENDER_SETTINGS,
        ),
    )

    assert checkpoint is not None
    assert Path(checkpoint).is_file()


def test_second_run_reuses_cached_scene(video_environment):
    env = video_environment

    first_result = run_pipeline(env)

    assert first_result.status == "completed"
    assert env["composer"].compose.call_count == 1

    second_result = run_pipeline(env)

    assert second_result.status == "completed"
    assert env["composer"].compose.call_count == 1

    assert second_result.scenes[0].video_path == (
        first_result.scenes[0].video_path
    )


def test_changed_image_regenerates_scene(video_environment):
    env = video_environment

    run_pipeline(env)

    assert env["composer"].compose.call_count == 1

    env["image_path"].write_bytes(b"image-changed")

    result = run_pipeline(env)

    assert result.status == "completed"
    assert env["composer"].compose.call_count == 2


def test_changed_audio_regenerates_scene(video_environment):
    env = video_environment

    run_pipeline(env)

    assert env["composer"].compose.call_count == 1

    env["audio_path"].write_bytes(b"audio-changed")

    result = run_pipeline(env)

    assert result.status == "completed"
    assert env["composer"].compose.call_count == 2


def test_invalid_cached_video_is_regenerated(video_environment):
    env = video_environment

    first_result = run_pipeline(env)

    assert first_result.status == "completed"
    assert env["composer"].compose.call_count == 1

    cached_path = Path(
        first_result.scenes[0].video_path
    )

    cached_path.write_bytes(b"corrupted-video")

    result = run_pipeline(env)

    assert result.status == "completed"
    assert env["composer"].compose.call_count == 2

    assert cached_path.read_bytes().startswith(
        b"generated-video:"
    )

def test_second_run_reuses_final_video(video_environment):
    env = video_environment

    first = run_pipeline(env)

    assert first.status == "completed"
    assert env["composer"].compose.call_count == 1
    assert env["ffmpeg"].concat_videos.call_count == 1

    second = run_pipeline(env)

    assert second.status == "completed"
    assert env["composer"].compose.call_count == 1
    assert env["ffmpeg"].concat_videos.call_count == 1

    assert second.final_video_path == first.final_video_path


def test_changed_scene_rebuilds_final_video(video_environment):
    env = video_environment

    first = run_pipeline(env)

    assert first.status == "completed"
    assert env["ffmpeg"].concat_videos.call_count == 1

    env["image_path"].write_bytes(b"changed-image")

    second = run_pipeline(env)

    assert second.status == "completed"
    assert env["composer"].compose.call_count == 2
    assert env["ffmpeg"].concat_videos.call_count == 2


def test_corrupted_final_video_is_reassembled(video_environment):
    env = video_environment

    first = run_pipeline(env)

    assert first.status == "completed"
    assert env["ffmpeg"].concat_videos.call_count == 1

    final_path = Path(first.final_video_path)
    final_path.write_bytes(b"corrupted-final-video")

    second = run_pipeline(env)

    assert second.status == "completed"
    assert env["composer"].compose.call_count == 1
    assert env["ffmpeg"].concat_videos.call_count == 2

    assert final_path.read_bytes() == b"final-video"


def test_final_video_checkpoint_preserves_scene_reuse(video_environment):
    env = video_environment

    first = run_pipeline(env)
    second = run_pipeline(env)

    assert first.status == "completed"
    assert second.status == "completed"

    assert env["composer"].compose.call_count == 1
    assert env["ffmpeg"].concat_videos.call_count == 1

    assert len(second.scenes) == 1
    assert second.scenes[0].status == "generated"