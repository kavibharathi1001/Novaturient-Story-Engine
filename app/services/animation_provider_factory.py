from __future__ import annotations

from app.services.ffmpeg_service import FFmpegService
from app.services.video_animation_provider import (
    ColabWanAnimationProvider,
    FFmpegMotionAnimationProvider,
    StaticVideoAnimationProvider,
    VideoAnimationProvider,
)
from app.settings import Settings


class AnimationProviderFactory:
    """Creates the configured VideoAnimationProvider."""

    @staticmethod
    def create(
        ffmpeg_service: FFmpegService | None = None,
    ) -> VideoAnimationProvider:
        settings = Settings()
        provider = (settings.animation_provider or "static").strip().lower()
        ffmpeg = ffmpeg_service or FFmpegService()

        if provider == "static":
            return StaticVideoAnimationProvider(ffmpeg_service=ffmpeg)

        if provider == "ffmpeg_motion":
            return FFmpegMotionAnimationProvider(ffmpeg_service=ffmpeg)

        if provider == "colab_wan":
            return ColabWanAnimationProvider(
                fallback_provider=FFmpegMotionAnimationProvider(ffmpeg_service=ffmpeg),
                colab_url=settings.colab_wan_url,
                api_key=settings.colab_wan_api_key,
                queue_dir=settings.colab_wan_queue_dir,
                ffmpeg_service=ffmpeg,
            )

        raise ValueError(
            f"Unsupported ANIMATION_PROVIDER: {provider}"
        )
