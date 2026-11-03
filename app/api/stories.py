from fastapi import APIRouter, HTTPException

from app.orchestrator.source_pipeline import SourcePipeline
from app.orchestrator.story_production_orchestrator import (
    StoryProductionOrchestrator,
)
from app.schemas.source_request import SourceRequest


router = APIRouter(
    prefix="/api/v1/stories",
    tags=["stories"],
)


@router.post("/process")
def process_story(
    request: SourceRequest,
):
    # -----------------------------------------------------
    # SOURCE PIPELINE
    # -----------------------------------------------------

    source_pipeline = SourcePipeline()

    source_result = source_pipeline.process(
        request
    )

    if not source_result.success:
        raise HTTPException(
            status_code=422,
            detail={
                "stage": source_result.stage,
                "errors": source_result.errors,
            },
        )

    story = source_result.story

    # -----------------------------------------------------
    # STORY PRODUCTION ORCHESTRATOR
    # -----------------------------------------------------

    orchestrator = StoryProductionOrchestrator()

    result = orchestrator.process(
        story
    )

    if not result.success:
        raise HTTPException(
            status_code=422,
            detail={
                "stage": result.stage,
                "errors": result.errors,
            },
        )

    # -----------------------------------------------------
    # RESPONSE
    # -----------------------------------------------------

    return {
        "success": True,
        "stage": result.stage,

        "story": story.model_dump(
            mode="json"
        ),

        "production": (
            result.production.model_dump(
                mode="json"
            )
            if result.production
            else None
        ),

        "media": {
            "manifest": (
                result.manifest.model_dump(
                    mode="json"
                )
                if result.manifest
                else None
            )
        },
    }