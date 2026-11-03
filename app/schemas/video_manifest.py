from __future__ import annotations

from pydantic import Field

from app.schemas.base import StrictSchemaModel


class VideoSceneManifestEntry(StrictSchemaModel):
    scene_id: str
    order: int
    status: str
    image_path: str
    audio_path: str | None = None
    video_path: str | None = None
    duration_seconds: float
    width: int
    height: int
    fps: int
    error: str | None = None


class VideoManifest(StrictSchemaModel):
    story_id: str
    production_id: str
    status: str
    scenes: list[VideoSceneManifestEntry] = Field(
        default_factory=list
    )
    final_video_path: str | None = None
    total_duration_seconds: float = 0.0
    error: str | None = None