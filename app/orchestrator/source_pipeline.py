from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib

from app.agents.extraction_agent import ExtractionAgent
from app.agents.fetch_agent import FetchAgent
from app.agents.rights_agent import RightsAgent
from app.agents.source_analysis_agent import SourceAnalysisAgent
from app.agents.story_agent import StoryAgent
from app.agents.validation_agent import ValidationAgent
from app.schemas.source_request import SourceRequest
from app.schemas.story import CanonicalStory
from app.services.story_repository import StoryRepository


@dataclass
class SourcePipelineResult:
    success: bool
    story: CanonicalStory | None
    stage: str
    errors: list[str]


class SourcePipeline:
    """
    Main source-to-canonical-story pipeline.

    Flow:

        SourceRequest
             ↓
        Source Resolution
             ↓
        Rights Evaluation
             ↓
        Text Extraction
             ↓
        Source Analysis
             ↓
        Tamil Story Adaptation
             ↓
        Deterministic Metadata
             ↓
        Validation
             ↓
        Repository
    """

    def __init__(
        self,
        fetch_agent=None,
        extraction_agent=None,
        rights_agent=None,
        source_analysis_agent=None,
        story_agent=None,
        validation_agent=None,
        repository=None,
    ):

        self.fetch_agent = (
            fetch_agent
            or FetchAgent()
        )

        self.extraction_agent = (
            extraction_agent
            or ExtractionAgent()
        )

        self.rights_agent = (
            rights_agent
            or RightsAgent()
        )

        self.source_analysis_agent = (
            source_analysis_agent
            or SourceAnalysisAgent()
        )

        self.story_agent = (
            story_agent
            or StoryAgent()
        )

        self.validation_agent = (
            validation_agent
            or ValidationAgent()
        )

        self.repository = (
            repository
            or StoryRepository()
        )

    # =========================================================
    # MAIN PIPELINE
    # =========================================================

    def process(
        self,
        request: SourceRequest,
    ) -> SourcePipelineResult:

        # -----------------------------------------------------
        # 1. Resolve source
        # -----------------------------------------------------

        source_text = None
        source_url = None
        source_title = None
        source_author = None
        source_publisher = None

        try:

            # ---------------------------------------------
            # Direct/original source
            # ---------------------------------------------

            if request.text:
                source_text = request.text.strip()

                source_url = request.url
                source_title = request.title
                source_author = request.author
                source_publisher = request.publisher

            # ---------------------------------------------
            # URL source
            # ---------------------------------------------

            elif request.url:

                fetched = self.fetch_agent.fetch(
                    request.url
                )

                source_text = fetched.text
                source_url = fetched.source_url
                source_title = (
                    request.title
                    or fetched.title
                )

                source_author = request.author
                source_publisher = request.publisher

            else:

                return SourcePipelineResult(
                    success=False,
                    story=None,
                    stage="source_resolution",
                    errors=[
                        (
                            "Either source text or "
                            "source URL is required."
                        )
                    ],
                )

        except Exception as exc:

            return SourcePipelineResult(
                success=False,
                story=None,
                stage="source_resolution",
                errors=[
                    f"Source resolution failed: {exc}"
                ],
            )

        # -----------------------------------------------------
        # 2. Validate source text
        # -----------------------------------------------------

        if not source_text:

            return SourcePipelineResult(
                success=False,
                story=None,
                stage="extraction",
                errors=[
                    "No readable source text was found."
                ],
            )

        # -----------------------------------------------------
        # 3. Rights evaluation
        # -----------------------------------------------------

        try:

            rights = self.rights_agent.evaluate(
                source_type=request.source_type,
                license_name=request.license_name,
                attribution_required=(
                    request.attribution_required
                ),
                attribution_text=(
                    request.attribution_text
                ),
                rights_confirmed=(
                    request.rights_confirmed
                ),
            )

        except Exception as exc:

            return SourcePipelineResult(
                success=False,
                story=None,
                stage="rights",
                errors=[
                    f"Rights evaluation failed: {exc}"
                ],
            )

        # -----------------------------------------------------
        # 4. Deterministic source hash
        # -----------------------------------------------------

        content_hash = hashlib.sha256(
            source_text.encode("utf-8")
        ).hexdigest()

        source_id = (
            f"src_{content_hash[:16]}"
        )

        deterministic_story_id = (
            f"story_{content_hash[:16]}"
        )

        # -----------------------------------------------------
        # 5. Source analysis
        # -----------------------------------------------------

        try:

            source_analysis = (
                self.source_analysis_agent.analyze(
                    source_text
                )
            )

        except Exception as exc:

            return SourcePipelineResult(
                success=False,
                story=None,
                stage="source_analysis",
                errors=[
                    f"Source analysis failed: {exc}"
                ],
            )

        # -----------------------------------------------------
        # 6. Story adaptation
        # -----------------------------------------------------

        try:

            story = self.story_agent.generate(
                story_text=source_text,
                source_analysis=source_analysis,
            )

        except Exception as exc:

            return SourcePipelineResult(
                success=False,
                story=None,
                stage="story",
                errors=[
                    f"Story generation failed: {exc}"
                ],
            )

        # -----------------------------------------------------
        # 7. Deterministic metadata
        #
        # The LLM does NOT control these fields.
        # -----------------------------------------------------

        story.metadata.story_id = (
            deterministic_story_id
        )

        story.source.source_id = (
            source_id
        )

        story.source.source_type = (
            request.source_type
        )

        story.source.url = (
            source_url
        )

        story.source.title = (
            request.title
            or source_title
            or source_analysis.title
            or story.metadata.title
        )

        story.source.author = (
            request.author
            or source_author
        )

        story.source.publisher = (
            request.publisher
            or source_publisher
        )

        story.source.language = (
            story.metadata.language
        )

        story.source.fetched_at = (
            datetime.now(timezone.utc).isoformat()
            if source_url
            else None
        )

        story.source.content_hash = (
            content_hash
        )

        story.rights = rights

        # -----------------------------------------------------
        # 8. Deterministic duration
        # -----------------------------------------------------

        total_seconds = sum(
            scene.estimated_duration_seconds
            for scene in story.scenes
        )

        if total_seconds > 0:

            story.metadata.estimated_duration_minutes = (
                (total_seconds + 59) // 60
            )

        # -----------------------------------------------------
        # 9. Deterministically remove accidental choices
        #
        # We do NOT silently modify content here.
        # The validator should reject them so the LLM
        # can be corrected/retried later.
        # -----------------------------------------------------

        validation = (
            self.validation_agent.validate(
                story
            )
        )

        # -----------------------------------------------------
        # 10. Validation failure
        # -----------------------------------------------------

        if not validation.valid:

            errors = [
                (
                    f"{issue.code}: "
                    f"{issue.message}"
                )
                for issue in validation.errors
            ]

            return SourcePipelineResult(
                success=False,
                story=story,
                stage="validation",
                errors=errors,
            )

        # -----------------------------------------------------
        # 11. Save story
        # -----------------------------------------------------

        try:

            self.repository.save(
                story
            )

        except Exception as exc:

            return SourcePipelineResult(
                success=False,
                story=story,
                stage="repository",
                errors=[
                    f"Story persistence failed: {exc}"
                ],
            )

        # -----------------------------------------------------
        # 12. Success
        # -----------------------------------------------------

        return SourcePipelineResult(
            success=True,
            story=story,
            stage="completed",
            errors=[],
        )