from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.base import StrictSchemaModel
from app.schemas.character_bible import CharacterVisualIdentity
from app.services.character_vault_repository import CharacterVaultRepository


router = APIRouter(
    prefix="/api/v1/characters",
    tags=["characters"],
)


class SaveVaultCharacterRequest(StrictSchemaModel):
    identity: CharacterVisualIdentity
    voice_id: str | None = None
    vault_id: str | None = None


def _serialize_record(record) -> dict:
    return {
        "vault_id": record.vault_id,
        "canonical_name": record.canonical_name,
        "tamil_name": record.tamil_name,
        "voice_id": record.voice_id,
        "identity": record.identity.model_dump(mode="json"),
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


@router.get("/vault")
def list_vault_characters(limit: int = 100):
    records = CharacterVaultRepository().list_characters(limit=limit)
    return {"characters": [_serialize_record(r) for r in records]}


@router.post("/vault", status_code=201)
def save_vault_character(payload: SaveVaultCharacterRequest):
    record = CharacterVaultRepository().save_character(
        payload.identity,
        voice_id=payload.voice_id,
        vault_id=payload.vault_id,
    )
    return _serialize_record(record)


@router.delete("/vault/{vault_id}")
def delete_vault_character(vault_id: str):
    deleted = CharacterVaultRepository().delete_character(vault_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Vault character '{vault_id}' not found.",
        )
    return {"deleted": True, "vault_id": vault_id}
