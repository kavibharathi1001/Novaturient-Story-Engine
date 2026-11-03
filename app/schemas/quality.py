from pydantic import Field

from .base import StrictSchemaModel


class QualityIssueSchema(StrictSchemaModel):
    code: str
    message: str
    severity: str
    path: str | None


class QualityResultSchema(StrictSchemaModel):
    approved: bool
    score: int = Field(
        ge=0,
        le=100,
    )
    summary: str
    issues: list[QualityIssueSchema]