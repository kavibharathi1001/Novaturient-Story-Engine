from pathlib import Path

import pytest

from app.services.video_checkpoint_service import (
    VideoCheckpointError,
    VideoCheckpointService,
)


def create_service(tmp_path):
    service = VideoCheckpointService(
        root_dir=tmp_path / "video_assets"
    )

    # Test checkpoint logic without requiring real MP4 files.
    service.validate_video = (
        lambda path: (
            Path(path).is_file()
            and Path(path).read_bytes() == b"valid-final-video"
        )
    )

    return service


def test_final_fingerprint_changes_when_scene_changes(tmp_path):
    service = create_service(tmp_path)

    scene_one = tmp_path / "scene_001.mp4"
    scene_two = tmp_path / "scene_002.mp4"

    scene_one.write_bytes(b"scene-one")
    scene_two.write_bytes(b"scene-two")

    first = service.fingerprint_final(
        scene_video_paths=[scene_one, scene_two],
        settings={"profile": "h264-aac-v1"},
    )

    scene_two.write_bytes(b"scene-two-changed")

    second = service.fingerprint_final(
        scene_video_paths=[scene_one, scene_two],
        settings={"profile": "h264-aac-v1"},
    )

    assert first != second


def test_final_fingerprint_changes_when_scene_order_changes(tmp_path):
    service = create_service(tmp_path)

    scene_one = tmp_path / "scene_001.mp4"
    scene_two = tmp_path / "scene_002.mp4"

    scene_one.write_bytes(b"scene-one")
    scene_two.write_bytes(b"scene-two")

    first = service.fingerprint_final(
        scene_video_paths=[scene_one, scene_two],
        settings={},
    )

    second = service.fingerprint_final(
        scene_video_paths=[scene_two, scene_one],
        settings={},
    )

    assert first != second


def test_final_fingerprint_changes_when_settings_change(tmp_path):
    service = create_service(tmp_path)

    scene = tmp_path / "scene.mp4"
    scene.write_bytes(b"scene")

    first = service.fingerprint_final(
        scene_video_paths=[scene],
        settings={"profile": "v1"},
    )

    second = service.fingerprint_final(
        scene_video_paths=[scene],
        settings={"profile": "v2"},
    )

    assert first != second


def test_final_fingerprint_rejects_empty_scene_list(tmp_path):
    service = create_service(tmp_path)

    with pytest.raises(ValueError):
        service.fingerprint_final(
            scene_video_paths=[],
            settings={},
        )


def test_final_checkpoint_can_be_saved_and_loaded(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "final.mp4"
    video.write_bytes(b"valid-final-video")

    service.save_final(
        production_id="production_test",
        fingerprint="fingerprint-one",
        video_path=video,
    )

    result = service.load_final(
        production_id="production_test",
        fingerprint="fingerprint-one",
    )

    assert result == str(video.resolve())


def test_changed_fingerprint_invalidates_final_checkpoint(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "final.mp4"
    video.write_bytes(b"valid-final-video")

    service.save_final(
        "production_test",
        "fingerprint-one",
        video,
    )

    result = service.load_final(
        "production_test",
        "fingerprint-two",
    )

    assert result is None


def test_corrupted_final_video_is_rejected(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "final.mp4"
    video.write_bytes(b"valid-final-video")

    service.save_final(
        "production_test",
        "fingerprint-one",
        video,
    )

    video.write_bytes(b"corrupted-video")

    result = service.load_final(
        "production_test",
        "fingerprint-one",
    )

    assert result is None


def test_save_rejects_invalid_final_video(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "invalid.mp4"
    video.write_bytes(b"invalid")

    with pytest.raises(VideoCheckpointError):
        service.save_final(
            "production_test",
            "fingerprint-one",
            video,
        )


def test_invalid_production_identifier_is_rejected(tmp_path):
    service = create_service(tmp_path)

    with pytest.raises(ValueError):
        service.load_final(
            "../outside",
            "fingerprint-one",
        )