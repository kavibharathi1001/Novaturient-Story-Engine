from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import (
    APIRouter,
    File,
    HTTPException,
    UploadFile,
)

from app.agents.pdf_agent import PDFAgent
from app.orchestrator.source_pipeline import SourcePipeline
from app.orchestrator.story_production_orchestrator import (
    StoryProductionOrchestrator,
)
from app.schemas.source_request import SourceRequest


router = APIRouter(
    prefix="/api/v1/stories",
    tags=["stories"],
)


MAX_PDF_SIZE = 20 * 1024 * 1024


@router.post("/process-pdf")
async def process_pdf(
    file: UploadFile = File(...),
):
    # -----------------------------------------------------
    # FILE VALIDATION
    # -----------------------------------------------------

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="PDF filename is required.",
        )

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded PDF is empty.",
        )

    if len(content) > MAX_PDF_SIZE:
        raise HTTPException(
            status_code=413,
            detail="PDF exceeds the 20 MB upload limit.",
        )

    temp_path = None

    try:
        # -------------------------------------------------
        # SAVE TEMPORARY PDF
        # -------------------------------------------------

        with NamedTemporaryFile(
            suffix=".pdf",
            delete=False,
        ) as temp_file:
            temp_file.write(content)
            temp_path = temp_file.name

        # -------------------------------------------------
        # PDF EXTRACTION
        # -------------------------------------------------

        pdf_agent = PDFAgent()

        extracted = pdf_agent.extract(
            temp_path
        )

        # -------------------------------------------------
        # SOURCE REQUEST
        # -------------------------------------------------

        request = SourceRequest(
            source_type="original",
            url=None,
            title=(
                extracted.title
                or file.filename
            ),
            author=extracted.author,
            publisher=None,
            text=extracted.text,
            license_name=None,
            attribution_required=False,
            attribution_text=None,
            rights_confirmed=False,
        )

        # -------------------------------------------------
        # SOURCE PIPELINE
        # -------------------------------------------------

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

        # -------------------------------------------------
        # STORY PRODUCTION ORCHESTRATOR
        # -------------------------------------------------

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

        # -------------------------------------------------
        # RESPONSE
        # -------------------------------------------------

        return {
            "success": True,
            "stage": result.stage,

            "source": {
                "filename": file.filename,
                "page_count": extracted.page_count,
                "title": extracted.title,
                "author": extracted.author,
            },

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

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "stage": "pdf_processing",
                "error": str(exc),
            },
        ) from exc

    finally:
        if temp_path:
            Path(temp_path).unlink(
                missing_ok=True
            )