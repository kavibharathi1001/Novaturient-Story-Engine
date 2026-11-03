from __future__ import annotations

from pathlib import Path

from app.services.ffmpeg_service import FFmpegService


class VideoSceneComposer:
    def __init__(
        self,
        ffmpeg_service: FFmpegService | None = None,
    ) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()

    def compose(
        self,
        *,
        image_path: str,
        audio_path: str,
        output_path: str,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> str:
        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        return self.ffmpeg.image_with_audio(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output,
            width=width,
            height=height,
            fps=fps,
        )