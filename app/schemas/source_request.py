from typing import Literal

from pydantic import Field

from .base import StrictSchemaModel


SourceType = Literal[
    "url",
    "original",
    "public_domain",
    "licensed",
]


class SourceRequest(StrictSchemaModel):
    source_type: SourceType

    url: str | None = None

    title: str | None = None

    author: str | None = None

    publisher: str | None = None

    text: str | None = None

    license_name: str | None = None

    attribution_required: bool = False

    attribution_text: str | None = None

    rights_confirmed: bool = False