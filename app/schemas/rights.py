from typing import Literal

from .base import StrictSchemaModel


RightsStatus = Literal[
    "ALLOWED",
    "REVIEW_REQUIRED",
    "BLOCKED",
    "UNKNOWN",
]


class RightsInfo(StrictSchemaModel):
    status: RightsStatus
    reason: str
    license_name: str | None
    attribution_required: bool
    attribution_text: str | None
    human_review_required: bool
