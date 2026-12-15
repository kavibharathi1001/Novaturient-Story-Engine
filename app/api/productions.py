from __future__ import annotations

import mimetypes
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import Field

from app.agents.production_validation_agent import ProductionValidationAgent
from app.agents.screenplay_agent import ScreenplayAgent
from app.schemas.base import StrictSchemaModel
from app.schemas.production_story import ProductionStory
from app.services.job_manager import get_job_manager
from app.services.production_qa_service import ProductionQAService
from app.services.production_repository import ProductionRepository
from app.services.story_repository import StoryRepository

PROJECT_ROOT = Path(__file__).resolve().parents[2]


router = APIRouter(
    prefix="/api/v1/productions",
    tags=["productions"],
)


class ScenePatchRequest(StrictSchemaModel):
    title: str | None = None
    narration: str | None = None
    dialogue: list[str] | None = None
    visual_description: str | None = None
    character_actions: list[str] | None = None
    character_expressions: list[str] | None = None
    camera_direction: str | None = None
    location: str | None = None
    duration_seconds: int | None = Field(default=None, gt=0)


class SceneRewriteRequest(StrictSchemaModel):
    instruction: str = Field(min_length=1)


class RenderProductionRequest(StrictSchemaModel):
    target_stage: Literal["media", "video"] = "media"


def _validate_updated_production(
    *,
    production: ProductionStory,
    story_id: str,
):
    canonical_story = StoryRepository().get(story_id)
    if canonical_story is None:
        canonical_story = SimpleNamespace(
            characters=[
                SimpleNamespace(character_id=cid)
                for cid in production.characters
            ]
        )
    scenes = production.scenes or []
    total_seconds = sum(scene.duration_seconds for scene in scenes)
    inferred_format = (
        "short"
        if (
            5 <= len(scenes) <= 8
            and total_seconds <= 180
            and production.target_duration_minutes <= 3
        )
        else "standard"
    )
    return ProductionValidationAgent(story_format=inferred_format).validate(
        production,
        canonical_story,
    )


def _format_validation_errors(validation) -> list[str]:
    return [
        f"{issue.code}: {issue.message}"
        for issue in validation.errors
    ]


def get_screenplay_agent() -> ScreenplayAgent:
    return ScreenplayAgent()


def _resolve_manifest_file(raw_path: str | None) -> Path | None:
    if not raw_path or not str(raw_path).strip():
        return None
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    resolved = candidate.resolve()
    if not resolved.is_file():
        return None
    return resolved


@router.get("")
def list_productions(limit: int = 50):
    records = ProductionRepository().list_recent(limit=limit)
    return {
        "productions": [
            {
                "production_id": record.production_id,
                "story_id": record.story_id,
                "title": record.production.title,
                "tamil_title": record.production.tamil_title,
                "status": record.status,
                "updated_at": record.updated_at,
            }
            for record in records
        ]
    }


@router.get("/{production_id}")
def get_production(production_id: str):
    record = ProductionRepository().get_by_id(production_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Production '{production_id}' not found.",
        )

    return {
        "production_id": record.production_id,
        "story_id": record.story_id,
        "status": record.status,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "production": record.production.model_dump(mode="json"),
        "character_bible": (
            record.character_bible.model_dump(mode="json")
            if record.character_bible
            else None
        ),
        "image_manifest": (
            record.image_manifest.model_dump(mode="json")
            if record.image_manifest
            else None
        ),
        "audio_manifest": (
            record.audio_manifest.model_dump(mode="json")
            if record.audio_manifest
            else None
        ),
        "video_manifest": (
            record.video_manifest.model_dump(mode="json")
            if record.video_manifest
            else None
        ),
    }


@router.patch("/{production_id}/scenes/{scene_id}")
def patch_scene(
    production_id: str,
    scene_id: str,
    payload: ScenePatchRequest,
):
    repo = ProductionRepository()
    record = repo.get_by_id(production_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Production '{production_id}' not found.",
        )

    existing_scene = next(
        (
            scene
            for scene in record.production.scenes
            if scene.scene_id == scene_id
        ),
        None,
    )
    if existing_scene is None:
        raise HTTPException(
            status_code=404,
            detail=f"Scene '{scene_id}' not found in '{production_id}'.",
        )

    updates = payload.model_dump(exclude_none=True)
    updated_scene = existing_scene.model_copy(update=updates)

    updated_record = repo.update_scene(production_id, updated_scene)
    assert updated_record is not None

    validation = _validate_updated_production(
        production=updated_record.production,
        story_id=updated_record.story_id,
    )

    return {
        "scene": updated_scene.model_dump(mode="json"),
        "validation_passed": validation.valid,
        "validation_errors": _format_validation_errors(validation),
    }


@router.post("/{production_id}/scenes/{scene_id}/rewrite")
def rewrite_scene(
    production_id: str,
    scene_id: str,
    payload: SceneRewriteRequest,
):
    repo = ProductionRepository()
    record = repo.get_by_id(production_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Production '{production_id}' not found.",
        )

    existing_scene = next(
        (
            scene
            for scene in record.production.scenes
            if scene.scene_id == scene_id
        ),
        None,
    )
    if existing_scene is None:
        raise HTTPException(
            status_code=404,
            detail=f"Scene '{scene_id}' not found in '{production_id}'.",
        )

    canonical_story = StoryRepository().get(record.story_id)
    rewritten_scene = get_screenplay_agent().rewrite_scene(
        story=canonical_story,
        production=record.production,
        scene_id=scene_id,
        instruction=payload.instruction,
    )

    updated_record = repo.update_scene(production_id, rewritten_scene)
    assert updated_record is not None

    validation = _validate_updated_production(
        production=updated_record.production,
        story_id=updated_record.story_id,
    )

    return {
        "scene": rewritten_scene.model_dump(mode="json"),
        "validation_passed": validation.valid,
        "validation_errors": _format_validation_errors(validation),
    }


@router.post("/{production_id}/render", status_code=202)
def render_production(
    production_id: str,
    payload: RenderProductionRequest | None = None,
):
    target_stage = payload.target_stage if payload is not None else "media"
    try:
        job = get_job_manager().submit_render_job(
            production_id,
            target_stage=target_stage,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Production '{production_id}' not found.",
        ) from exc

    return {
        "job_id": job.job_id,
        "status": job.status,
        "production_id": production_id,
        "target_stage": job.target_stage,
    }


@router.get("/{production_id}/assets/image/{scene_id}")
def get_scene_image_asset(
    production_id: str,
    scene_id: str,
):
    record = ProductionRepository().get_by_id(production_id)
    if record is None or record.image_manifest is None:
        raise HTTPException(
            status_code=404,
            detail=f"Image manifest not found for '{production_id}'.",
        )

    asset_entry = next(
        (
            asset
            for asset in record.image_manifest.assets
            if asset.scene_id == scene_id
        ),
        None,
    )
    if asset_entry is None:
        raise HTTPException(
            status_code=404,
            detail=f"Scene image '{scene_id}' not found in manifest.",
        )

    file_path = _resolve_manifest_file(asset_entry.file_path)
    if file_path is None:
        raise HTTPException(
            status_code=404,
            detail=f"Scene image file missing for '{scene_id}'.",
        )

    media_type, _ = mimetypes.guess_type(str(file_path))
    return FileResponse(
        path=str(file_path),
        media_type=media_type or "application/octet-stream",
        filename=file_path.name,
    )


@router.get("/{production_id}/assets/video")
def get_final_video_asset(production_id: str):
    record = ProductionRepository().get_by_id(production_id)
    if record is None or record.video_manifest is None:
        raise HTTPException(
            status_code=404,
            detail=f"Video manifest not found for '{production_id}'.",
        )

    video_path = _resolve_manifest_file(
        record.video_manifest.final_video_path
    )
    if video_path is None:
        raise HTTPException(
            status_code=404,
            detail=f"Final video not found for '{production_id}'.",
        )

    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=video_path.name,
    )


@router.get("/{production_id}/quality-report")
def get_quality_report(production_id: str):
    record = ProductionRepository().get_by_id(production_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Production '{production_id}' not found.",
        )

    story = StoryRepository().get(record.story_id)
    report = ProductionQAService().evaluate(record, story=story)
    return report.model_dump(mode="json")
