from typing import Literal

from pydantic import Field

from app.schemas.base import StrictSchemaModel


AudioType = Literal[
    "narration",
    "dialogue",
    "music",
    "sound_effect",
]


AudioStatus = Literal[
    "planned",
    "skipped",
    "generated",
    "failed",
]


class AudioAssetSpec(StrictSchemaModel):
    """
    Deterministic specification for one audio asset.
    """

    asset_id: str
    story_id: str
    production_id: str
    scene_id: str

    audio_type: AudioType

    text: str | None = None

    character_id: str | None = None

    voice_id: str | None = None

    language: str = "ta"

    duration_seconds: float | None = None

    mood: str | None = None

    sound_description: str | None = None

    priority: int = 1


class AudioManifestEntry(StrictSchemaModel):
    """
    Generated/planned audio asset record.
    """

    asset_id: str
    story_id: str
    production_id: str
    scene_id: str

    audio_type: AudioType

    status: AudioStatus

    provider: str

    text: str | None = None

    character_id: str | None = None

    voice_id: str | None = None

    language: str = "ta"

    duration_seconds: float | None = None

    file_path: str | None = None

    error: str | None = None


class AudioManifest(StrictSchemaModel):
    """
    Complete audio manifest for a production.
    """

    story_id: str
    production_id: str

    assets: list[AudioManifestEntry] = Field(
        default_factory=list
    )