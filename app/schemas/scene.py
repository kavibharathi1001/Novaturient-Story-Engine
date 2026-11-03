from typing import Literal

from .base import StrictSchemaModel


SceneType = Literal[
    "narration",
    "dialogue",
    "action",
    "ending",
]


class DialogueLine(StrictSchemaModel):
    character_id: str
    text: str
    emotion: str | None


class StoryChoice(StrictSchemaModel):
    choice_id: str
    text: str
    consequence: str | None
    next_scene_id: str | None


class Scene(StrictSchemaModel):
    scene_id: str
    order: int
    scene_type: SceneType
    title: str
    summary: str
    narration: str | None
    dialogue: list[DialogueLine]
    visual_description: str | None
    background_description: str | None
    music_mood: str | None
    sound_effects: list[str]
    choices: list[StoryChoice]
    estimated_duration_seconds: int
