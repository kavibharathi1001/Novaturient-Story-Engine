from dataclasses import dataclass, field

from app.orchestrator.source_pipeline import SourcePipeline
from app.orchestrator.story_production_orchestrator import (
    StoryProductionOrchestrator,
)
from app.orchestrator.story_video_pipeline import StoryVideoPipeline
from app.schemas.audio_asset import AudioManifest
from app.schemas.production_story import ProductionStory
from app.schemas.source_request import SourceRequest
from app.schemas.story import CanonicalStory
from app.schemas.video_manifest import VideoManifest


@dataclass
class StoryToVideoResult:
    """Result of the complete source-to-video workflow."""

    success: bool
    stage: str
    story: CanonicalStory | None = None
    production: ProductionStory | None = None
    audio_manifest: AudioManifest | None = None
    video_manifest: VideoManifest | None = None
    errors: list[str] = field(default_factory=list)


class StoryToVideoOrchestrator:
    """
    Connect source resolution, story adaptation, screenplay
    production, illustration generation, audio production,
    and final video assembly.
    """

    def __init__(
        self,
        source_pipeline=None,
        production_pipeline=None,
        media_production_pipeline=None,
        story_video_pipeline=None,
    ):
        self.source_pipeline = (
            source_pipeline
            if source_pipeline is not None
            else SourcePipeline()
        )

        # Reuse the existing production orchestrator's
        # configured screenplay and media pipelines.
        existing_orchestrator = None

        if (
            production_pipeline is None
            or media_production_pipeline is None
        ):
            existing_orchestrator = StoryProductionOrchestrator()

        self.production_pipeline = (
            production_pipeline
            if production_pipeline is not None
            else existing_orchestrator.production_pipeline
        )

        self.media_production_pipeline = (
            media_production_pipeline
            if media_production_pipeline is not None
            else existing_orchestrator.media_production_pipeline
        )

        self.story_video_pipeline = (
            story_video_pipeline
            if story_video_pipeline is not None
            else StoryVideoPipeline(
                media_pipeline=self.media_production_pipeline,
            )
        )

    def process(
        self,
        request: SourceRequest,
    ) -> StoryToVideoResult:
        """Execute the complete story-to-video workflow."""

        if request is None:
            return StoryToVideoResult(
                success=False,
                stage="input",
                errors=["SourceRequest is required."],
            )

        # --------------------------------------------------
        # Stage 1: Source resolution and canonical story
        # --------------------------------------------------

        try:
            source_result = self.source_pipeline.process(request)
        except Exception as exc:
            return StoryToVideoResult(
                success=False,
                stage="source",
                errors=[f"Source processing failed: {exc}"],
            )

        if not source_result.success or source_result.story is None:
            return StoryToVideoResult(
                success=False,
                stage=getattr(
                    source_result,
                    "stage",
                    "source",
                ),
                story=getattr(source_result, "story", None),
                errors=list(
                    getattr(source_result, "errors", [])
                    or ["Source processing did not produce a story."]
                ),
            )

        story = source_result.story

        # --------------------------------------------------
        # Stage 2: Screenplay generation and validation
        # --------------------------------------------------

        try:
            production_result = self.production_pipeline.process(
                story
            )
        except Exception as exc:
            return StoryToVideoResult(
                success=False,
                stage="production",
                story=story,
                errors=[f"Screenplay production failed: {exc}"],
            )

        if (
            not production_result.success
            or production_result.production is None
        ):
            return StoryToVideoResult(
                success=False,
                stage=getattr(
                    production_result,
                    "stage",
                    "production",
                ),
                story=story,
                production=getattr(
                    production_result,
                    "production",
                    None,
                ),
                errors=list(
                    getattr(production_result, "errors", [])
                    or ["Screenplay production failed."]
                ),
            )

        production = production_result.production

        # --------------------------------------------------
        # Stage 3: Illustrations, narration, and final MP4
        # --------------------------------------------------

        try:
            video_result = self.story_video_pipeline.process(
                story=story,
                production=production,
            )
        except Exception as exc:
            return StoryToVideoResult(
                success=False,
                stage="video",
                story=story,
                production=production,
                errors=[f"Story-to-video processing failed: {exc}"],
            )

        if not video_result.success:
            return StoryToVideoResult(
                success=False,
                stage="video",
                story=story,
                production=production,
                audio_manifest=video_result.audio_manifest,
                video_manifest=video_result.video_manifest,
                errors=list(
                    video_result.errors
                    or ["Video production failed."]
                ),
            )

        # --------------------------------------------------
        # Stage 4: Completed
        # --------------------------------------------------

        return StoryToVideoResult(
            success=True,
            stage="completed",
            story=story,
            production=production,
            audio_manifest=video_result.audio_manifest,
            video_manifest=video_result.video_manifest,
            errors=[],
        )
