from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
import json
from typing import Any

from pydantic import BaseModel

from app.schemas.asset_manifest import AssetManifest
from app.schemas.audio_asset import AudioManifest
from app.schemas.character_bible import CharacterBibleSchema
from app.schemas.production_story import ProductionScene, ProductionStory
from app.schemas.video_manifest import VideoManifest
from app.services.database import get_connection, initialize_database, run_with_db_retry


@dataclass
class ProductionRecord:
    production_id: str
    story_id: str
    production: ProductionStory
    character_bible: CharacterBibleSchema | None
    image_manifest: AssetManifest | None
    audio_manifest: AudioManifest | None
    video_manifest: VideoManifest | None
    status: str
    created_at: str
    updated_at: str


def _serialize_optional(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, BaseModel):
        return value.model_dump_json(ensure_ascii=False)

    if is_dataclass(value):
        return json.dumps(asdict(value), ensure_ascii=False)

    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)

    raise TypeError(
        f"Unsupported Blackboard payload type: {type(value).__name__}"
    )


def _deserialize_optional(raw: str | None, model_type: type[BaseModel]):
    if not raw:
        return None
    return model_type.model_validate(json.loads(raw))


class ProductionRepository:
    """SQLite Blackboard repository for productions and their stage artifacts."""

    def __init__(self) -> None:
        initialize_database()

    @staticmethod
    def _derive_story_id(production: ProductionStory) -> str:
        prefix = "production_"
        if production.production_id.startswith(prefix):
            return production.production_id[len(prefix):]
        return production.production_id

    @staticmethod
    def _row_to_record(row) -> ProductionRecord:
        production = ProductionStory.model_validate(
            json.loads(row["production_json"])
        )
        character_bible = _deserialize_optional(
            row["character_bible_json"],
            CharacterBibleSchema,
        )
        image_manifest = _deserialize_optional(
            row["image_manifest_json"],
            AssetManifest,
        )
        audio_manifest = _deserialize_optional(
            row["audio_manifest_json"],
            AudioManifest,
        )
        video_manifest = _deserialize_optional(
            row["video_manifest_json"],
            VideoManifest,
        )
        return ProductionRecord(
            production_id=row["production_id"],
            story_id=row["story_id"],
            production=production,
            character_bible=character_bible,
            image_manifest=image_manifest,
            audio_manifest=audio_manifest,
            video_manifest=video_manifest,
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save(
        self,
        *,
        production: ProductionStory,
        story_id: str | None = None,
        character_bible: CharacterBibleSchema | Any | None = None,
        image_manifest: AssetManifest | None = None,
        audio_manifest: AudioManifest | None = None,
        video_manifest: VideoManifest | None = None,
        status: str = "screenplay_ready",
    ) -> ProductionRecord:
        now = datetime.now(timezone.utc).isoformat()
        resolved_story_id = story_id or self._derive_story_id(production)

        if character_bible is not None and not isinstance(
            character_bible, CharacterBibleSchema
        ):
            if is_dataclass(character_bible):
                character_bible = CharacterBibleSchema.model_validate(
                    asdict(character_bible)
                )
            elif isinstance(character_bible, dict):
                character_bible = CharacterBibleSchema.model_validate(
                    character_bible
                )

        production_json = production.model_dump_json(ensure_ascii=False)
        character_bible_json = _serialize_optional(character_bible)
        image_manifest_json = _serialize_optional(image_manifest)
        audio_manifest_json = _serialize_optional(audio_manifest)
        video_manifest_json = _serialize_optional(video_manifest)

        connection = get_connection()
        try:
            connection.execute(
                """
                INSERT INTO productions (
                    production_id,
                    story_id,
                    production_json,
                    character_bible_json,
                    image_manifest_json,
                    audio_manifest_json,
                    video_manifest_json,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(production_id)
                DO UPDATE SET
                    story_id = excluded.story_id,
                    production_json = excluded.production_json,
                    character_bible_json = COALESCE(
                        excluded.character_bible_json,
                        productions.character_bible_json
                    ),
                    image_manifest_json = COALESCE(
                        excluded.image_manifest_json,
                        productions.image_manifest_json
                    ),
                    audio_manifest_json = COALESCE(
                        excluded.audio_manifest_json,
                        productions.audio_manifest_json
                    ),
                    video_manifest_json = COALESCE(
                        excluded.video_manifest_json,
                        productions.video_manifest_json
                    ),
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (
                    production.production_id,
                    resolved_story_id,
                    production_json,
                    character_bible_json,
                    image_manifest_json,
                    audio_manifest_json,
                    video_manifest_json,
                    status,
                    now,
                    now,
                ),
            )
            connection.commit()
        finally:
            connection.close()

        saved = self.get_by_id(production.production_id)
        assert saved is not None
        return saved

    def get_by_id(self, production_id: str) -> ProductionRecord | None:
        def _op() -> ProductionRecord | None:
            connection = get_connection()
            try:
                row = connection.execute(
                    """
                    SELECT *
                    FROM productions
                    WHERE production_id = ?
                    """,
                    (production_id,),
                ).fetchone()
                if row is None:
                    return None
                return self._row_to_record(row)
            finally:
                connection.close()

        return run_with_db_retry(_op)

    def list_by_story_id(self, story_id: str) -> list[ProductionRecord]:
        def _op() -> list[ProductionRecord]:
            connection = get_connection()
            try:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM productions
                    WHERE story_id = ?
                    ORDER BY updated_at DESC
                    """,
                    (story_id,),
                ).fetchall()
                return [self._row_to_record(row) for row in rows]
            finally:
                connection.close()

        return run_with_db_retry(_op)

    def list_recent(self, limit: int = 50) -> list[ProductionRecord]:
        def _op() -> list[ProductionRecord]:
            connection = get_connection()
            try:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM productions
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
                return [self._row_to_record(row) for row in rows]
            finally:
                connection.close()

        return run_with_db_retry(_op)

    def update_scene(
        self,
        production_id: str,
        updated_scene: ProductionScene,
        *,
        status: str | None = None,
    ) -> ProductionRecord | None:
        existing = self.get_by_id(production_id)
        if existing is None:
            return None

        replaced = False
        new_scenes: list[ProductionScene] = []
        for scene in existing.production.scenes:
            if scene.scene_id == updated_scene.scene_id:
                new_scenes.append(updated_scene)
                replaced = True
            else:
                new_scenes.append(scene)

        if not replaced:
            raise ValueError(
                f"Scene '{updated_scene.scene_id}' not found in "
                f"production '{production_id}'."
            )

        total_seconds = sum(scene.duration_seconds for scene in new_scenes)
        updated_production = existing.production.model_copy(
            update={
                "scenes": new_scenes,
                "target_duration_minutes": max(
                    1, (total_seconds + 59) // 60
                ),
            }
        )

        return self.save(
            production=updated_production,
            story_id=existing.story_id,
            status=status or existing.status,
        )
