from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.schemas.source_request import SourceRequest
from app.services.job_manager import get_job_manager


router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["jobs"],
)


class CreateJobRequest(SourceRequest):
    target_stage: Literal["screenplay", "media", "video"] = "media"
    story_format: Literal["standard", "short"] = "short"


@router.post("", status_code=202)
def create_job(request: CreateJobRequest):
    source_request = SourceRequest(
        source_type=request.source_type,
        url=request.url,
        title=request.title,
        author=request.author,
        publisher=request.publisher,
        text=request.text,
        license_name=request.license_name,
        attribution_required=request.attribution_required,
        attribution_text=request.attribution_text,
        rights_confirmed=request.rights_confirmed,
    )
    job = get_job_manager().submit_job(
        source_request,
        target_stage=request.target_stage,
        story_format=request.story_format,
    )
    return {
        "job_id": job.job_id,
        "status": job.status,
        "target_stage": job.target_stage,
        "story_format": request.story_format,
    }


@router.get("/{job_id}")
def get_job(job_id: str):
    job = get_job_manager().get_job(job_id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail=f"Job '{job_id}' not found.",
        )
    return asdict(job)


@router.get("/{job_id}/stream")
def stream_job(job_id: str):
    stream = get_job_manager().stream_events(job_id)
    if stream is None:
        raise HTTPException(
            status_code=404,
            detail=f"Job '{job_id}' not found.",
        )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
