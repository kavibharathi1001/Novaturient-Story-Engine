from .base import StrictSchemaModel


class ProductionScene(StrictSchemaModel):
    scene_id: str
    order: int
    duration_seconds: int
    title: str
    purpose: str
    narration: str
    dialogue: list[str]

    # MUST contain canonical Character.character_id values only.
    characters: list[str]

    location: str
    character_actions: list[str]
    character_expressions: list[str]
    camera_direction: str
    visual_description: str
    transition: str
    music_mood: str | None
    sound_effects: list[str]

class ProductionStory(StrictSchemaModel):
    production_id: str

    title: str
    tamil_title: str

    target_duration_minutes: int
    language: str

    characters: list[str]
    scenes: list[ProductionScene]

    global_visual_style: str
    narration_style: str
    music_style: str


class SceneBeatOutline(StrictSchemaModel):
    scene_id: str
    order: int
    duration_seconds: int
    title: str
    purpose: str
    location: str
    characters: list[str]
    beat_summary: str
    emotional_tone: str = "warm"
    transition_hint: str = "fade_out"


class SceneSkeleton(StrictSchemaModel):
    production_id: str
    title: str
    tamil_title: str
    target_duration_minutes: int
    language: str
    characters: list[str]
    global_visual_style: str
    narration_style: str
    music_style: str
    scenes: list[SceneBeatOutline]


class ActScenesBatch(StrictSchemaModel):
    scenes: list[ProductionScene]