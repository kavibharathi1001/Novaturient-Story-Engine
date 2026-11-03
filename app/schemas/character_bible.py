from .base import StrictSchemaModel


class CharacterVisualIdentity(StrictSchemaModel):
    character_id: str

    canonical_name: str
    tamil_name: str | None

    species: str
    age_description: str

    body_description: str
    face_description: str
    hair_description: str

    skin_or_body_color: str
    eye_description: str

    clothing_description: str
    primary_colors: list[str]

    accessories: list[str]

    personality_visual_cues: list[str]
    expression_range: list[str]

    distinctive_features: list[str]

    visual_prompt_anchor: str


class CharacterBibleSchema(StrictSchemaModel):
    story_id: str
    characters: list[CharacterVisualIdentity]