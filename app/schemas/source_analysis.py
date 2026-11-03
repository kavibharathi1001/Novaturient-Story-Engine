from .base import StrictSchemaModel


class SourceCharacter(StrictSchemaModel):
    name: str
    role: str
    description: str | None


class SourceEvent(StrictSchemaModel):
    event_id: str
    order: int
    description: str
    characters_involved: list[str]
    location: str | None


class SourceStoryAnalysis(StrictSchemaModel):
    title: str | None
    language: str
    genre: str
    setting: str | None

    characters: list[SourceCharacter]

    beginning: str
    major_events: list[SourceEvent]

    central_conflict: str
    climax: str
    resolution: str
    ending: str

    important_details: list[str]