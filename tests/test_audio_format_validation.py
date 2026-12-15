import subprocess

from app.services.asset_checkpoint_service import (
    AssetCheckpointService,
)
from app.services.audio_duration import (
    get_audio_duration,
    get_mp3_duration,
)


def test_valid_mp3_is_accepted(tmp_path, monkeypatch):
    mp3 = tmp_path / "sample.mp3"
    mp3.write_bytes(b"fake mp3 data")

    class MockResult:
        stdout = "2.500000\n"

    def mock_run(*args, **kwargs):
        return MockResult()

    monkeypatch.setattr(subprocess, "run", mock_run)

    assert AssetCheckpointService.validate_asset_file(mp3)


def test_invalid_mp3_is_rejected(tmp_path, monkeypatch):
    mp3 = tmp_path / "broken.mp3"
    mp3.write_bytes(b"broken audio")

    def mock_run(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(subprocess, "run", mock_run)

    assert not AssetCheckpointService.validate_asset_file(mp3)


def test_mp3_duration_is_calculated(tmp_path, monkeypatch):
    mp3 = tmp_path / "sample.mp3"
    mp3.write_bytes(b"fake mp3 data")

    class MockResult:
        stdout = "3.750000\n"

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: MockResult(),
    )

    assert get_mp3_duration(mp3) == 3.75


def test_invalid_mp3_duration_is_rejected(tmp_path, monkeypatch):
    mp3 = tmp_path / "invalid.mp3"
    mp3.write_bytes(b"fake mp3 data")

    class MockResult:
        stdout = "nan"

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: MockResult(),
    )

    try:
        get_mp3_duration(mp3)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_get_audio_duration_rejects_unsupported_format(tmp_path):
    audio = tmp_path / "sample.ogg"
    audio.write_bytes(b"audio")

    try:
        get_audio_duration(audio)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_ffprobe_resolution_falls_back_to_bundled_tools(tmp_path, monkeypatch):
    import shutil
    from app.services import ffmpeg_service as ffmpeg_mod

    fake_root = tmp_path / "project"
    bundled_ffprobe = (
        fake_root
        / "tools"
        / "ffmpeg"
        / "extracted"
        / "ffmpeg-test"
        / "bin"
        / "ffprobe.exe"
    )
    bundled_ffprobe.parent.mkdir(parents=True, exist_ok=True)
    bundled_ffprobe.write_bytes(b"")

    fake_module_path = fake_root / "app" / "services" / "ffmpeg_service.py"
    fake_module_path.parent.mkdir(parents=True, exist_ok=True)
    fake_module_path.write_text("", encoding="utf-8")

    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setattr(ffmpeg_mod, "__file__", str(fake_module_path))

    resolved = ffmpeg_mod.FFmpegService.resolve_ffprobe()
    assert resolved == str(bundled_ffprobe.resolve())


def test_mp3_helpers_use_resolved_ffprobe(tmp_path, monkeypatch):
    from app.services.ffmpeg_service import FFmpegService

    mp3 = tmp_path / "sample.mp3"
    mp3.write_bytes(b"fake mp3 data")

    seen_commands = []

    class MockResult:
        stdout = "4.250000\n"

    def mock_run(cmd, *args, **kwargs):
        seen_commands.append(cmd[0])
        return MockResult()

    monkeypatch.setattr(
        FFmpegService,
        "resolve_ffprobe",
        classmethod(lambda cls, explicit_path=None: "/custom/tools/ffprobe.exe"),
    )
    monkeypatch.setattr(subprocess, "run", mock_run)

    assert AssetCheckpointService.validate_asset_file(mp3) is True
    assert get_mp3_duration(mp3) == 4.25
    assert seen_commands == [
        "/custom/tools/ffprobe.exe",
        "/custom/tools/ffprobe.exe",
    ]
