from __future__ import annotations

from abc import ABC, abstractmethod
import base64
import json
import logging
from pathlib import Path
import shutil

import httpx

from app.services.ffmpeg_service import FFmpegService


logger = logging.getLogger(__name__)


class VideoAnimationProvider(ABC):
    """Provider-independent interface for animating a scene image with audio."""

    provider_name: str = "base"

    @abstractmethod
    def animate_scene(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str = "",
        prompt: str = "",
        is_hero_scene: bool = False,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> Path:
        raise NotImplementedError


class StaticVideoAnimationProvider(VideoAnimationProvider):
    """Default static-frame video renderer delegating to FFmpeg image_with_audio."""

    provider_name = "static"

    def __init__(self, ffmpeg_service: FFmpegService | None = None) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()

    def animate_scene(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str = "",
        prompt: str = "",
        is_hero_scene: bool = False,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> Path:
        rendered = self.ffmpeg.image_with_audio(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output_path,
            width=width,
            height=height,
            fps=fps,
        )
        return Path(rendered)


class FFmpegMotionAnimationProvider(VideoAnimationProvider):
    """Offline Intel-i3-friendly Ken Burns motion provider using FFmpeg zoompan."""

    provider_name = "ffmpeg_motion"

    def __init__(self, ffmpeg_service: FFmpegService | None = None) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()

    def animate_scene(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str = "",
        prompt: str = "",
        is_hero_scene: bool = False,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> Path:
        rendered = self.ffmpeg.image_with_motion_and_audio(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output_path,
            camera_direction=camera_direction,
            duration_seconds=duration_seconds if duration_seconds > 0 else None,
            width=width,
            height=height,
            fps=fps,
        )
        return Path(rendered)


class ColabWanAnimationProvider(VideoAnimationProvider):
    """
    Personal dev GPU worker provider for hero scenes via Drive queue or HTTP tunnel.

    Automatically falls back to FFmpegMotionAnimationProvider for non-hero scenes
    or whenever the Colab worker is unconfigured or unreachable.
    """

    provider_name = "colab_wan"

    def __init__(
        self,
        *,
        fallback_provider: VideoAnimationProvider | None = None,
        colab_url: str | None = None,
        api_key: str | None = None,
        queue_dir: str | Path | None = None,
        ffmpeg_service: FFmpegService | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()
        self.fallback_provider = (
            fallback_provider
            or FFmpegMotionAnimationProvider(self.ffmpeg)
        )
        self.colab_url = (colab_url or "").strip() or None
        self.api_key = (api_key or "").strip() or None
        self.queue_dir = Path(queue_dir) if queue_dir else None
        self.timeout = timeout

    def _fallback(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str,
        prompt: str,
        is_hero_scene: bool,
        width: int,
        height: int,
        fps: int,
    ) -> Path:
        return self.fallback_provider.animate_scene(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output_path,
            duration_seconds=duration_seconds,
            camera_direction=camera_direction,
            prompt=prompt,
            is_hero_scene=is_hero_scene,
            width=width,
            height=height,
            fps=fps,
        )

    def _try_drive_queue(
        self,
        *,
        scene_id: str,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str,
        prompt: str,
    ) -> Path | None:
        assert self.queue_dir is not None
        self.queue_dir.mkdir(parents=True, exist_ok=True)

        queue_file = self.queue_dir / "animation_queue.json"
        entries: list[dict] = []
        if queue_file.is_file():
            try:
                loaded = json.loads(queue_file.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    entries = loaded
            except (OSError, json.JSONDecodeError):
                entries = []

        rendered_candidate = self.queue_dir / f"{scene_id}.mp4"
        if rendered_candidate.is_file() and rendered_candidate.stat().st_size > 0:
            dest = Path(output_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(rendered_candidate, dest)
            return dest

        if not any(item.get("scene_id") == scene_id for item in entries if isinstance(item, dict)):
            entries.append(
                {
                    "scene_id": scene_id,
                    "image_path": str(Path(image_path)),
                    "audio_path": str(Path(audio_path)),
                    "output_path": str(Path(output_path)),
                    "duration_seconds": duration_seconds,
                    "camera_direction": camera_direction,
                    "prompt": prompt,
                    "status": "queued",
                }
            )
            queue_file.write_text(
                json.dumps(entries, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        return None

    def _try_http_tunnel(
        self,
        *,
        scene_id: str,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str,
        prompt: str,
        width: int,
        height: int,
        fps: int,
    ) -> Path | None:
        assert self.colab_url is not None
        endpoint = f"{self.colab_url.rstrip('/')}/animate"
        headers: dict[str, str] = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key

        payload = {
            "scene_id": scene_id,
            "prompt": prompt,
            "camera_direction": camera_direction,
            "duration_seconds": duration_seconds,
            "width": width,
            "height": height,
            "fps": fps,
            "image_base64": base64.b64encode(
                Path(image_path).read_bytes()
            ).decode("ascii"),
            "audio_base64": base64.b64encode(
                Path(audio_path).read_bytes()
            ).decode("ascii"),
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    endpoint,
                    json=payload,
                    headers=headers,
                )
            if response.status_code != 200 or not response.content:
                logger.warning(
                    "Colab Wan HTTP worker returned status %s for %s; falling back.",
                    response.status_code,
                    scene_id,
                )
                return None

            dest = Path(output_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(response.content)
            return dest
        except Exception as exc:
            logger.warning(
                "Colab Wan HTTP worker unavailable for %s (%s); falling back.",
                scene_id,
                exc,
            )
            return None

    def animate_scene(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        duration_seconds: float,
        camera_direction: str = "",
        prompt: str = "",
        is_hero_scene: bool = False,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> Path:
        if not is_hero_scene:
            return self._fallback(
                image_path=image_path,
                audio_path=audio_path,
                output_path=output_path,
                duration_seconds=duration_seconds,
                camera_direction=camera_direction,
                prompt=prompt,
                is_hero_scene=is_hero_scene,
                width=width,
                height=height,
                fps=fps,
            )

        scene_id = Path(output_path).stem

        if self.queue_dir is not None:
            queued_result = self._try_drive_queue(
                scene_id=scene_id,
                image_path=image_path,
                audio_path=audio_path,
                output_path=output_path,
                duration_seconds=duration_seconds,
                camera_direction=camera_direction,
                prompt=prompt,
            )
            if queued_result is not None:
                return queued_result

        if self.colab_url is not None:
            http_result = self._try_http_tunnel(
                scene_id=scene_id,
                image_path=image_path,
                audio_path=audio_path,
                output_path=output_path,
                duration_seconds=duration_seconds,
                camera_direction=camera_direction,
                prompt=prompt,
                width=width,
                height=height,
                fps=fps,
            )
            if http_result is not None:
                return http_result

        return self._fallback(
            image_path=image_path,
            audio_path=audio_path,
            output_path=output_path,
            duration_seconds=duration_seconds,
            camera_direction=camera_direction,
            prompt=prompt,
            is_hero_scene=is_hero_scene,
            width=width,
            height=height,
            fps=fps,
        )
