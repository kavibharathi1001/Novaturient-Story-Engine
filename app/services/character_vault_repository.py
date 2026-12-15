from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib

from app.schemas.character_bible import CharacterVisualIdentity
from app.services.database import get_connection, initialize_database


@dataclass
class CharacterVaultRecord:
    vault_id: str
    canonical_name: str
    tamil_name: str | None
    voice_id: str | None
    identity: CharacterVisualIdentity
    created_at: str
    updated_at: str


class CharacterVaultRepository:
    """SQLite persistence for cross-episode pinned CharacterVisualIdentity records."""

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _default_vault_id(canonical_name: str) -> str:
        digest = hashlib.sha256(
            canonical_name.strip().lower().encode("utf-8")
        ).hexdigest()[:12]
        return f"vault_{digest}"

    @staticmethod
    def _row_to_record(row) -> CharacterVaultRecord:
        return CharacterVaultRecord(
            vault_id=row["vault_id"],
            canonical_name=row["canonical_name"],
            tamil_name=row["tamil_name"],
            voice_id=row["voice_id"],
            identity=CharacterVisualIdentity.model_validate_json(row["identity_json"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save_character(
        self,
        identity: CharacterVisualIdentity,
        *,
        voice_id: str | None = None,
        vault_id: str | None = None,
    ) -> CharacterVaultRecord:
        initialize_database()
        now = self._utc_now()
        vid = (vault_id or "").strip() or self._default_vault_id(identity.canonical_name)
        identity_json = identity.model_dump_json()

        connection = get_connection()
        try:
            existing = connection.execute(
                "SELECT created_at FROM character_vault WHERE vault_id = ?",
                (vid,),
            ).fetchone()
            created_at = existing["created_at"] if existing else now

            connection.execute(
                """
                INSERT INTO character_vault (
                    vault_id,
                    canonical_name,
                    tamil_name,
                    voice_id,
                    identity_json,
                    created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(vault_id) DO UPDATE SET
                    canonical_name = excluded.canonical_name,
                    tamil_name = excluded.tamil_name,
                    voice_id = excluded.voice_id,
                    identity_json = excluded.identity_json,
                    updated_at = excluded.updated_at
                """,
                (
                    vid,
                    identity.canonical_name,
                    identity.tamil_name,
                    voice_id,
                    identity_json,
                    created_at,
                    now,
                ),
            )
            connection.commit()
            row = connection.execute(
                "SELECT * FROM character_vault WHERE vault_id = ?",
                (vid,),
            ).fetchone()
            return self._row_to_record(row)
        finally:
            connection.close()

    def list_characters(self, limit: int = 100) -> list[CharacterVaultRecord]:
        initialize_database()
        connection = get_connection()
        try:
            rows = connection.execute(
                "SELECT * FROM character_vault ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_record(row) for row in rows]
        finally:
            connection.close()

    def get_by_id(self, vault_id: str) -> CharacterVaultRecord | None:
        initialize_database()
        connection = get_connection()
        try:
            row = connection.execute(
                "SELECT * FROM character_vault WHERE vault_id = ?",
                (vault_id,),
            ).fetchone()
            return self._row_to_record(row) if row else None
        finally:
            connection.close()

    def find_by_name(self, name: str) -> CharacterVaultRecord | None:
        initialize_database()
        needle = (name or "").strip().lower()
        if not needle:
            return None
        connection = get_connection()
        try:
            row = connection.execute(
                """
                SELECT * FROM character_vault
                WHERE LOWER(canonical_name) = ?
                   OR LOWER(COALESCE(tamil_name, '')) = ?
                LIMIT 1
                """,
                (needle, needle),
            ).fetchone()
            return self._row_to_record(row) if row else None
        finally:
            connection.close()

    def delete_character(self, vault_id: str) -> bool:
        initialize_database()
        connection = get_connection()
        try:
            cursor = connection.execute(
                "DELETE FROM character_vault WHERE vault_id = ?",
                (vault_id,),
            )
            connection.commit()
            return cursor.rowcount > 0
        finally:
            connection.close()
