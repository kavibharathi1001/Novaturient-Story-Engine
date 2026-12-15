from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.agents.pdf_agent import PDFAgent
from app.schemas.base import StrictSchemaModel
from app.schemas.source_request import SourceRequest
from app.services.job_manager import get_job_manager


router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["jobs"],
)


class CreateJobRequest(SourceRequest):
    target_stage: Literal["screenplay", "media", "video"] = "media"
    story_format: Literal["standard", "short"] = "short"
    pinned_character_ids: list[str] = Field(default_factory=list)
    pause_after_skeleton: bool = False


class ApproveBeatsRequest(StrictSchemaModel):
    approved: bool = True
    beats: list[dict[str, Any]] | None = None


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
        pinned_character_ids=request.pinned_character_ids,
        pause_after_skeleton=request.pause_after_skeleton,
    )
    return {
        "job_id": job.job_id,
        "status": job.status,
        "target_stage": job.target_stage,
        "story_format": request.story_format,
    }


MAX_PDF_SIZE = 20 * 1024 * 1024


def _parse_pinned_ids(raw: str) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


@router.post("/pdf", status_code=202)
async def create_pdf_job(
    file: UploadFile = File(...),
    title: str | None = Form(None),
    target_stage: Literal["screenplay", "media", "video"] = Form("media"),
    story_format: Literal["short", "standard"] = Form("short"),
    rights_confirmed: bool = Form(True),
    pause_after_skeleton: bool = Form(False),
    pinned_character_ids: str = Form(""),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=422,
            detail="Only .pdf files are supported.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=422,
            detail="Uploaded PDF is empty.",
        )
    if len(content) > MAX_PDF_SIZE:
        raise HTTPException(
            status_code=422,
            detail="PDF exceeds the 20 MB upload limit.",
        )

    temp_path: str | None = None
    try:
        with NamedTemporaryFile(suffix=".pdf", delete=False) as temp_file:
            temp_file.write(content)
            temp_path = temp_file.name

        extracted = PDFAgent().extract(temp_path)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Could not extract readable text from PDF: {exc}",
        ) from exc
    finally:
        if temp_path:
            Path(temp_path).unlink(missing_ok=True)

    extracted_title = (title or "").strip() or extracted.title or file.filename
    source_request = SourceRequest(
        source_type="original",
        url=None,
        title=extracted_title,
        author=extracted.author,
        publisher=None,
        text=extracted.text,
        license_name=None,
        attribution_required=False,
        attribution_text=None,
        rights_confirmed=rights_confirmed,
    )
    job = get_job_manager().submit_job(
        source_request,
        target_stage=target_stage,
        story_format=story_format,
        pinned_character_ids=_parse_pinned_ids(pinned_character_ids),
        pause_after_skeleton=pause_after_skeleton,
    )
    return {
        "job_id": job.job_id,
        "status": job.status,
        "target_stage": job.target_stage,
        "story_format": story_format,
        "extracted_title": extracted_title,
        "page_count": extracted.page_count,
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


@router.post("/{job_id}/approve-beats", status_code=202)
def approve_beats(job_id: str, payload: ApproveBeatsRequest | None = None):
    body = payload or ApproveBeatsRequest()
    try:
        job = get_job_manager().approve_beats(
            job_id,
            beats=body.beats,
            approved=body.approved,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "job_id": job.job_id,
        "status": job.status,
    }
