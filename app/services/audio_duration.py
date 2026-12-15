import math
import subprocess
from pathlib import Path
import wave

from app.services.ffmpeg_service import FFmpegService


def get_wav_duration(file_path: str | Path) -> float:
    """Return WAV duration in seconds."""

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path}")

    with wave.open(str(path), "rb") as wav:
        frame_count = wav.getnframes()
        frame_rate = wav.getframerate()

        if frame_rate <= 0 or frame_count <= 0:
            raise ValueError("Invalid WAV audio parameters.")

        return frame_count / frame_rate


def get_mp3_duration(file_path: str | Path) -> float:
    """Return MP3 duration using FFprobe."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    ffprobe_path = FFmpegService.resolve_ffprobe()

    result = subprocess.run(
        [
            ffprobe_path,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    duration = float(result.stdout.strip())

    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid MP3 duration.")

    return duration


def get_audio_duration(file_path: str | Path) -> float:
    """Determine duration based on the audio file extension."""

    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".wav":
        return get_wav_duration(path)

    if suffix == ".mp3":
        return get_mp3_duration(path)

    raise ValueError(f"Unsupported audio format: {suffix}")
