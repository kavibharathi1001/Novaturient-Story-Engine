from collections.abc import Callable
from dataclasses import dataclass, field
import hashlib
import inspect
from typing import Any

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
from app.services.checkpoint_service import (
    CheckpointError,
    CheckpointService,
)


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
    Connect source resolution, screenplay production,
    illustration generation, audio production and video assembly.

    Checkpointing is optional and enabled through dependency injection.
    """

    def __init__(
        self,
        source_pipeline=None,
        production_pipeline=None,
        media_production_pipeline=None,
        story_video_pipeline=None,
        checkpoint_service=None,
    ):
        self.source_pipeline = (
            source_pipeline
            if source_pipeline is not None
            else SourcePipeline()
        )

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

        self.checkpoint_service = checkpoint_service

    @staticmethod
    def _screenplay_checkpoint_identity(
        story: CanonicalStory,
        request_fingerprint: str,
    ) -> tuple[str, str]:
        """Build a stable screenplay checkpoint identity."""

        content_hash = story.source.content_hash

        if not content_hash:
            content_hash = CheckpointService.fingerprint_request(
                story.model_dump(mode="json")
            )

        identity = CheckpointService.fingerprint_request({
            "story_id": story.metadata.story_id,
            "source_content_hash": content_hash,
            "request_fingerprint": request_fingerprint,
        })

        checkpoint_id = f"story_{identity[:24]}"

        return checkpoint_id, identity

    def _load_checkpoint(
        self,
        *,
        production_id: str,
        stage: str,
        fingerprint: str,
        model_type,
    ):
        if self.checkpoint_service is None:
            return None

        try:
            return self.checkpoint_service.load(
                production_id=production_id,
                stage=stage,
                request_fingerprint=fingerprint,
                model_type=model_type,
            )
        except (CheckpointError, ValueError):
            # A corrupt or incompatible checkpoint must not
            # prevent a fresh production attempt.
            return None

    def _save_checkpoint(
        self,
        *,
        production_id: str,
        stage: str,
        fingerprint: str,
        model,
    ) -> None:
        if self.checkpoint_service is None:
            return

        try:
            self.checkpoint_service.save(
                production_id=production_id,
                stage=stage,
                request_fingerprint=fingerprint,
                model=model,
            )
        except (CheckpointError, ValueError, OSError):
            # Checkpoint storage is an optimization.
            # A storage failure must not invalidate successful work.
            return

    @staticmethod
    def _emit_progress(
        on_progress: Callable[[str, dict[str, Any]], None] | None,
        event: str,
        payload: dict[str, Any],
    ) -> None:
        if on_progress is not None:
            on_progress(event, payload)

    @staticmethod
    def _accepts_on_progress(fn: Any) -> bool:
        try:
            signature = inspect.signature(fn)
        except (TypeError, ValueError):
            return False

        for param in signature.parameters.values():
            if (
                param.name == "on_progress"
                or param.kind == inspect.Parameter.VAR_KEYWORD
            ):
                return True
        return False

    def process(
        self,
        request: SourceRequest,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> StoryToVideoResult:
        """Execute the complete story-to-video workflow."""

        if request is None:
            return StoryToVideoResult(
                success=False,
                stage="input",
                errors=["SourceRequest is required."],
            )

        checkpoint_enabled = self.checkpoint_service is not None

        try:
            request_fingerprint = (
                CheckpointService.fingerprint_request(request)
                if checkpoint_enabled
                else None
            )
        except Exception as exc:
            return StoryToVideoResult(
                success=False,
                stage="input",
                errors=[f"Request fingerprint failed: {exc}"],
            )

        # --------------------------------------------------
        # Stage 1: Source resolution and canonical story
        # --------------------------------------------------

        story = None

        source_checkpoint_id = (
            f"source_{request_fingerprint[:24]}"
            if checkpoint_enabled
            else None
        )

        # Only direct text sources are cached.
        # URL sources must always be fetched again.
        cache_source = bool(
            checkpoint_enabled
            and request.text
        )

        if cache_source:
            story = self._load_checkpoint(
                production_id=source_checkpoint_id,
                stage="source",
                fingerprint=request_fingerprint,
                model_type=CanonicalStory,
            )

        if story is None:
            self._emit_progress(
                on_progress,
                "stage_changed",
                {"stage": "source"},
            )
            try:
                source_result = self.source_pipeline.process(request)

            except Exception as exc:
                return StoryToVideoResult(
                    success=False,
                    stage="source",
                    errors=[f"Source processing failed: {exc}"],
                )

            if (
                not source_result.success
                or source_result.story is None
            ):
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

            if cache_source:
                self._save_checkpoint(
                    production_id=source_checkpoint_id,
                    stage="source",
                    fingerprint=request_fingerprint,
                    model=story,
                )

        # --------------------------------------------------
        # Stage 2: Screenplay generation and validation
        # --------------------------------------------------

        screenplay_checkpoint_id = None
        screenplay_fingerprint = None
        production = None

        if checkpoint_enabled:
            (
                screenplay_checkpoint_id,
                screenplay_fingerprint,
            ) = self._screenplay_checkpoint_identity(
                story,
                request_fingerprint,
            )

            production = self._load_checkpoint(
                production_id=screenplay_checkpoint_id,
                stage="screenplay",
                fingerprint=screenplay_fingerprint,
                model_type=ProductionStory,
            )

        if production is None:
            self._emit_progress(
                on_progress,
                "stage_changed",
                {"stage": "production"},
            )
            try:
                if (
                    on_progress is not None
                    and self._accepts_on_progress(self.production_pipeline.process)
                ):
                    production_result = self.production_pipeline.process(
                        story,
                        on_progress=on_progress,
                    )
                else:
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

            self._save_checkpoint(
                production_id=screenplay_checkpoint_id,
                stage="screenplay",
                fingerprint=screenplay_fingerprint,
                model=production,
            )

        # --------------------------------------------------
        # Stage 3: Illustrations, narration, and final MP4
        # --------------------------------------------------

        try:
            if (
                on_progress is not None
                and self._accepts_on_progress(self.story_video_pipeline.process)
            ):
                video_result = self.story_video_pipeline.process(
                    story=story,
                    production=production,
                    on_progress=on_progress,
                )
            else:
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
