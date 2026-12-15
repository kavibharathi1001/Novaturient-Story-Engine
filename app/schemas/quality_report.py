from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.schemas.base import StrictSchemaModel


class ProductionQualityReport(StrictSchemaModel):
    production_id: str
    story_id: str
    quality_score: int = Field(ge=0, le=100)
    status: Literal["PASS", "WARN", "FAIL"]
    story_metrics: dict[str, Any]
    screenplay_metrics: dict[str, Any]
    visual_metrics: dict[str, Any]
    audio_metrics: dict[str, Any]
    video_metrics: dict[str, Any]
    issues: list[str]
    recommended_repairs: list[str]
