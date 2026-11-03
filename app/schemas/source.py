
from typing import Literal

from pydantic import Field

from .base import StrictSchemaModel


class SourceInfo(StrictSchemaModel):
    source_id: str = Field(min_length=3)

    source_type: Literal[
        "url",
        "original",
        "public_domain",
        "licensed",
    ]

    url: str | None
    title: str | None
    author: str | None
    publisher: str | None

    language: Literal[
        "ta",
        "en",
        "hi",
        "ml",
        "te",
        "kn",
    ]

    fetched_at: str | None
    content_hash: str | None

