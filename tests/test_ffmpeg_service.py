from pathlib import Path
import struct
import wave
import zlib

import pytest

from app.services.ffmpeg_service import FFmpegService


def create_test_wav(path: Path) -> None:
    sample_rate = 8000
    duration_seconds = 1
    frame_count = sample_rate * duration_seconds

    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * frame_count)


def create_test_image(path: Path) -> None:
    """Create a valid 32x32 RGB PNG without external dependencies."""

    width = 32
    height = 32

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        content = chunk_type + data
        checksum = zlib.crc32(content) & 0xFFFFFFFF
        return (
            struct.pack(">I", len(data))
            + content
            + struct.pack(">I", checksum)
        )

    # Every pixel is black. Each PNG scanline starts with filter byte 0.
    raw_pixels = b"".join(
        b"\x00" + (b"\x00\x00\x00" * width)
        for _ in range(height)
    )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(
            b"IHDR",
            struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0),
        )
        + chunk(b"IDAT", zlib.compress(raw_pixels))
        + chunk(b"IEND", b"")
    )

    path.write_bytes(png)


@pytest.fixture
def ffmpeg_service():
    return FFmpegService()


def test_ffmpeg_service_creates_video_from_image_and_audio(
    tmp_path,
    ffmpeg_service,
):
    image_path = tmp_path / "scene.png"
    audio_path = tmp_path / "scene.wav"
    output_path = tmp_path / "scene_001.mp4"

    create_test_image(image_path)
    create_test_wav(audio_path)

    result = ffmpeg_service.image_with_audio(
        image_path=image_path,
        audio_path=audio_path,
        output_path=output_path,
        width=320,
        height=180,
        fps=10,
    )

    assert Path(result).resolve() == output_path.resolve()
    assert output_path.is_file()
    assert output_path.stat().st_size > 0

    duration = ffmpeg_service.probe_duration(output_path)
    assert 0.5 <= duration <= 1.5


def test_ffmpeg_service_concatenates_videos(
    tmp_path,
    ffmpeg_service,
):
    video_1 = tmp_path / "scene_001.mp4"
    video_2 = tmp_path / "scene_002.mp4"
    output = tmp_path / "final.mp4"

    for video_path in (video_1, video_2):
        ffmpeg_service.run(
            [
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=320x180:r=10",
                "-t",
                "1",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                str(video_path),
            ]
        )

    result = ffmpeg_service.concat_videos(
        [video_1, video_2],
        output,
    )

    assert Path(result).resolve() == output.resolve()
    assert output.is_file()
    assert output.stat().st_size > 0

    duration = ffmpeg_service.probe_duration(output)
    assert 1.5 < duration < 2.5