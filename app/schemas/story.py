from typing import Literal

from .base import StrictSchemaModel
from .character import Character
from .rights import RightsInfo
from .scene import Scene
from .source import SourceInfo


AgeGroup = Literal[
    "3-5",
    "6-8",
    "9-12",
]


class VocabularyItem(StrictSchemaModel):
    word: str
    tamil_meaning: str
    example_sentence: str | None


class QuizQuestion(StrictSchemaModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str | None


class LearningInfo(StrictSchemaModel):
    moral: str | None
    values: list[str]
    vocabulary: list[VocabularyItem]
    quiz: list[QuizQuestion]


class StoryMetadata(StrictSchemaModel):
    story_id: str
    title: str
    tamil_title: str | None
    language: str
    age_group: AgeGroup
    category: str
    tags: list[str]
    estimated_duration_minutes: int


class CanonicalStory(StrictSchemaModel):
    metadata: StoryMetadata
    source: SourceInfo
    rights: RightsInfo
    characters: list[Character]
    scenes: list[Scene]
    learning: LearningInfo
    content_warnings: list[str]
    created_by: str
    schema_version: str