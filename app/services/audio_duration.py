from pathlib import Path
import wave


def get_wav_duration(file_path: str | Path) -> float:
    """
    Return WAV duration in seconds.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the WAV has invalid audio parameters.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Audio file not found: {path}"
        )

    with wave.open(str(path), "rb") as wav:
        frame_count = wav.getnframes()
        frame_rate = wav.getframerate()

        if frame_rate <= 0:
            raise ValueError(
                f"Invalid WAV sample rate: {frame_rate}"
            )

        return frame_count / frame_rate
