from typing import Literal

from .base import StrictSchemaModel


CharacterRole = Literal[
    "protagonist",
    "supporting",
    "antagonist",
    "narrator",
    "companion",
    "animal",
    "other",
]


class Character(StrictSchemaModel):
    character_id: str
    name: str
    tamil_name: str | None
    role: CharacterRole
    species: str | None
    age_description: str | None
    personality: list[str]
    appearance: str | None
    abilities: list[str]
    relationships: list[str]
    voice_notes: str | None