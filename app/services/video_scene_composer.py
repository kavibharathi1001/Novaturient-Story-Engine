from __future__ import annotations

from pathlib import Path

from app.services.animation_provider_factory import AnimationProviderFactory
from app.services.ffmpeg_service import FFmpegService
from app.services.video_animation_provider import VideoAnimationProvider


class VideoSceneComposer:
    def __init__(
        self,
        ffmpeg_service: FFmpegService | None = None,
        animation_provider: VideoAnimationProvider | None = None,
    ) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()
        self.animation_provider = (
            animation_provider
            or AnimationProviderFactory.create(self.ffmpeg)
        )

    def compose(
        self,
        *,
        image_path: str,
        audio_path: str,
        output_path: str,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
        duration_seconds: float | None = None,
        camera_direction: str = "",
        prompt: str = "",
        is_hero_scene: bool = False,
    ) -> str:
        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        effective_duration = (
            float(duration_seconds)
            if duration_seconds is not None and duration_seconds > 0
            else (
                self.ffmpeg.probe_duration(audio_path)
                if getattr(self.animation_provider, "provider_name", "static") != "static"
                else 0.0
            )
        )

        rendered = self.animation_provider.animate_scene(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output,
            duration_seconds=effective_duration,
            camera_direction=camera_direction,
            prompt=prompt,
            is_hero_scene=is_hero_scene,
            width=width,
            height=height,
            fps=fps,
        )
        return str(rendered)