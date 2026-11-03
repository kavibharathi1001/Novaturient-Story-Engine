from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class FFmpegError(RuntimeError):
    """Raised when an FFmpeg operation fails."""


class FFmpegService:
    def __init__(
        self,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
    ) -> None:
        self.ffmpeg = self._resolve_executable(
            ffmpeg_path,
            "ffmpeg.exe",
        )
        self.ffprobe = self._resolve_executable(
            ffprobe_path,
            "ffprobe.exe",
        )

    @staticmethod
    def _resolve_executable(
        explicit_path: str | None,
        executable_name: str,
    ) -> str:
        # 1. Explicit path supplied by caller.
        if explicit_path:
            path = Path(explicit_path)
            if path.exists():
                return str(path.resolve())

        # 2. Normal system PATH.
        system_path = shutil.which(executable_name)

        if system_path:
            return system_path

        # 3. Project-bundled FFmpeg.
        project_root = Path(__file__).resolve().parents[2]
        ffmpeg_root = project_root / "tools" / "ffmpeg"

        candidates = [
            ffmpeg_root / "bin" / executable_name,
        ]

        extracted_root = ffmpeg_root / "extracted"

        if extracted_root.exists():
            candidates.extend(
                extracted_root.glob(
                    f"*/bin/{executable_name}"
                )
            )

        for candidate in candidates:
            if candidate.is_file():
                return str(candidate.resolve())

        raise FileNotFoundError(
            f"{executable_name} was not found. "
            "Install FFmpeg, add it to PATH, or place the "
            f"FFmpeg distribution under: {ffmpeg_root}"
        )

    def run(
        self,
        args: list[str],
        *,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        command = [self.ffmpeg, "-y", *args]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
        )

        if check and result.returncode != 0:
            raise FFmpegError(
                "FFmpeg command failed.\n\n"
                f"Command: {' '.join(command)}\n\n"
                f"STDOUT:\n{result.stdout}\n\n"
                f"STDERR:\n{result.stderr}"
            )

        return result

    def probe_duration(
        self,
        file_path: str | Path,
    ) -> float:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Media file not found: {path}"
            )

        command = [
            self.ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise FFmpegError(
                f"FFprobe failed for: {path}\n"
                f"{result.stderr}"
            )

        try:
            return float(result.stdout.strip())
        except ValueError as exc:
            raise FFmpegError(
                "Invalid duration returned by FFprobe: "
                f"{result.stdout!r}"
            ) from exc

    def image_with_audio(
        self,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        *,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> str:
        image = Path(image_path)
        audio = Path(audio_path)
        output = Path(output_path)

        if not image.exists():
            raise FileNotFoundError(
                f"Image file not found: {image}"
            )

        if not audio.exists():
            raise FileNotFoundError(
                f"Audio file not found: {audio}"
            )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        duration = self.probe_duration(audio)

        self.run(
            [
                "-loop",
                "1",
                "-i",
                str(image),
                "-i",
                str(audio),
                "-t",
                f"{duration:.3f}",
                "-vf",
                (
                    f"scale={width}:{height}:"
                    "force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
                ),
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                str(output),
            ]
        )

        if not output.exists():
            raise FFmpegError(
                "FFmpeg completed but output was not created: "
                f"{output}"
            )

        if output.stat().st_size == 0:
            raise FFmpegError(
                f"FFmpeg created an empty output: {output}"
            )

        return str(output)
    
    def concat_videos(
        self,
        video_paths: list[str | Path],
        output_path: str | Path,
    ) -> str:
        """Concatenate compatible video files into one MP4."""

        if not video_paths:
            raise ValueError(
                "At least one video is required for concatenation."
            )

        normalized_paths = [
            Path(path).resolve()
            for path in video_paths
        ]

        for path in normalized_paths:
            if not path.is_file():
                raise FileNotFoundError(
                    f"Video file not found: {path}"
                )

        output = Path(output_path).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)

        # Prevent accidentally overwriting an input video.
        if output in normalized_paths:
            raise ValueError(
                "Output path must not match an input video."
            )

        concat_file = output.parent / (
            f"{output.stem}_concat.txt"
        )

        try:
            lines = []

            for path in normalized_paths:
                # Escape characters used by FFmpeg's concat demuxer.
                escaped_path = (
                    path.as_posix()
                    .replace("'", r"'\''")
                )
                lines.append(f"file '{escaped_path}'")

            concat_file.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8",
            )

            self.run(
                [
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_file),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(output),
                ]
            )

        finally:
            if concat_file.exists():
                concat_file.unlink()

        if not output.is_file():
            raise FFmpegError(
                f"Concatenation output was not created: {output}"
            )

        if output.stat().st_size == 0:
            raise FFmpegError(
                f"Concatenation output is empty: {output}"
            )

        return str(output)


    