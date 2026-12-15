import json

from pathlib import Path
from unittest.mock import patch

import pytest

from app.services.video_checkpoint_service import (
    VideoCheckpointError,
    VideoCheckpointService,
)


def create_service(tmp_path):
    return VideoCheckpointService(
        root_dir=tmp_path / "video_assets"
    )


def test_fingerprint_changes_when_image_changes(tmp_path):
    service = create_service(tmp_path)

    image = tmp_path / "scene.png"
    audio = tmp_path / "scene.wav"

    image.write_bytes(b"image-one")
    audio.write_bytes(b"audio-one")

    first = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"width": 1920, "height": 1080},
    )

    image.write_bytes(b"image-two")

    second = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"width": 1920, "height": 1080},
    )

    assert first != second


def test_fingerprint_changes_when_audio_changes(tmp_path):
    service = create_service(tmp_path)

    image = tmp_path / "scene.png"
    audio = tmp_path / "scene.wav"

    image.write_bytes(b"image-one")
    audio.write_bytes(b"audio-one")

    first = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"fps": 24},
    )

    audio.write_bytes(b"audio-two")

    second = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"fps": 24},
    )

    assert first != second


def test_fingerprint_changes_when_render_settings_change(tmp_path):
    service = create_service(tmp_path)

    image = tmp_path / "scene.png"
    audio = tmp_path / "scene.wav"

    image.write_bytes(b"image")
    audio.write_bytes(b"audio")

    first = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"fps": 24},
    )

    second = service.fingerprint_scene(
        image_path=image,
        audio_path=audio,
        settings={"fps": 30},
    )

    assert first != second


def test_fingerprint_requires_existing_input_files(tmp_path):
    service = create_service(tmp_path)

    image = tmp_path / "missing.png"
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")

    with pytest.raises(FileNotFoundError):
        service.fingerprint_scene(
            image_path=image,
            audio_path=audio,
            settings={},
        )


def test_invalid_video_is_rejected(tmp_path):
    service = create_service(tmp_path)

    invalid_video = tmp_path / "invalid.mp4"
    invalid_video.write_bytes(b"not-a-real-video")

    assert service.validate_video(invalid_video) is False


def test_missing_video_is_rejected(tmp_path):
    service = create_service(tmp_path)

    assert service.validate_video(
        tmp_path / "missing.mp4"
    ) is False


def test_checkpoint_reuses_matching_video(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "scene.mp4"
    video.write_bytes(b"test-video")

    service.validate_video = lambda path: True

    service.save_scene(
        production_id="production_test",
        scene_id="scene_001",
        fingerprint="fingerprint-one",
        video_path=video,
    )

    result = service.load_scene(
        production_id="production_test",
        scene_id="scene_001",
        fingerprint="fingerprint-one",
    )

    assert result == str(video.resolve())


def test_changed_fingerprint_invalidates_checkpoint(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "scene.mp4"
    video.write_bytes(b"test-video")

    service.validate_video = lambda path: True

    service.save_scene(
        "production_test",
        "scene_001",
        "fingerprint-one",
        video,
    )

    result = service.load_scene(
        "production_test",
        "scene_001",
        "fingerprint-two",
    )

    assert result is None


def test_corrupted_checkpoint_is_ignored(tmp_path):
    service = create_service(tmp_path)

    checkpoint = (
        tmp_path
        / "video_assets"
        / "production_test"
        / "scene_001.json"
    )

    checkpoint.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    checkpoint.write_text(
        "{invalid json",
        encoding="utf-8",
    )

    assert service.load_scene(
        "production_test",
        "scene_001",
        "fingerprint-one",
    ) is None


def test_invalid_identifier_is_rejected(tmp_path):
    service = create_service(tmp_path)

    with pytest.raises(ValueError):
        service._checkpoint_path(
            "../outside",
            "scene_001",
        )


def test_save_rejects_invalid_video(tmp_path):
    service = create_service(tmp_path)

    video = tmp_path / "invalid.mp4"
    video.write_bytes(b"invalid")

    with pytest.raises(VideoCheckpointError):
        service.save_scene(
            "production_test",
            "scene_001",
            "fingerprint-one",
            video,
        )


def test_video_checkpoint_service_defaults_to_resolved_ffprobe(monkeypatch):
    from app.services.ffmpeg_service import FFmpegService

    monkeypatch.setattr(
        FFmpegService,
        "resolve_ffprobe",
        classmethod(lambda cls, explicit_path=None: "/resolved/tools/ffprobe.exe"),
    )

    service = VideoCheckpointService()
    assert service.ffprobe_path == "/resolved/tools/ffprobe.exe"

    explicit = VideoCheckpointService(ffprobe_path="/explicit/ffprobe")
    assert explicit.ffprobe_path == "/explicit/ffprobe"