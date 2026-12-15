from collections.abc import Callable
from dataclasses import dataclass
import inspect
from typing import Any

from app.orchestrator.production_pipeline import ProductionPipeline
from app.orchestrator.media_production_pipeline import MediaProductionPipeline
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline

from app.agents.character_bible_agent import CharacterBibleAgent
from app.agents.visual_consistency_agent import VisualConsistencyAgent
from app.services.scene_prompt_builder import ScenePromptBuilder
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.image_provider_factory import ImageProviderFactory
from app.services.asset_manifest_builder import AssetManifestBuilder
from app.services.asset_checkpoint_service import AssetCheckpointService


@dataclass
class StoryProductionResult:
    success: bool
    stage: str
    production: object | None
    manifest: object | None
    errors: list[str]
    character_bible: object | None = None


class StoryProductionOrchestrator:
    """
    End-to-end production boundary with image checkpoint recovery.
    """

    def __init__(
        self,
        production_pipeline=None,
        media_production_pipeline=None,
        asset_checkpoint_service=None,
        story_format: str = "standard",
    ):
        self.story_format = (story_format or "standard").strip().lower()
        self.production_pipeline = (
            production_pipeline
            or ProductionPipeline(story_format=self.story_format)
        )

        self.asset_checkpoint_service = (
            asset_checkpoint_service
            if asset_checkpoint_service is not None
            else AssetCheckpointService()
        )

        self.media_production_pipeline = (
            media_production_pipeline
            or self._create_media_production_pipeline()
        )

    def _create_media_production_pipeline(self):
        media_pipeline = MediaAssetPipeline(
            image_provider=ImageProviderFactory.create(),
            checkpoint_service=self.asset_checkpoint_service,
            production_id="pending",
        )

        return MediaProductionPipeline(
            character_bible_agent=CharacterBibleAgent(),
            visual_consistency_agent=VisualConsistencyAgent(),
            scene_prompt_builder=ScenePromptBuilder(),
            scene_asset_builder=SceneAssetBuilder(story_format=self.story_format),
            media_asset_pipeline=media_pipeline,
            asset_manifest_builder=AssetManifestBuilder(),
            story_format=self.story_format,
        )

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
        story,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> StoryProductionResult:
        if story is None:
            return StoryProductionResult(
                success=False,
                stage="input",
                production=None,
                manifest=None,
                errors=["CanonicalStory is required."],
            )

        if (
            on_progress is not None
            and self._accepts_on_progress(self.production_pipeline.process)
        ):
            production_result = self.production_pipeline.process(
                story,
                on_progress=on_progress,
            )
        else:
            production_result = self.production_pipeline.process(story)

        if not production_result.success:
            return StoryProductionResult(
                success=False,
                stage=production_result.stage,
                production=production_result.production,
                manifest=None,
                errors=production_result.errors,
            )

        if production_result.production is None:
            return StoryProductionResult(
                success=False,
                stage="production",
                production=None,
                manifest=None,
                errors=[
                    "Production pipeline succeeded without "
                    "returning a ProductionStory."
                ],
            )

        production = production_result.production

        # Assign the actual stable production ID before image recovery.
        media_asset_pipeline = getattr(
            self.media_production_pipeline,
            "media_asset_pipeline",
            None,
        )

        if (
            media_asset_pipeline is not None
            and media_asset_pipeline.checkpoint_service is not None
        ):
            media_asset_pipeline.production_id = production.production_id

        if (
            on_progress is not None
            and self._accepts_on_progress(self.media_production_pipeline.process)
        ):
            media_result = self.media_production_pipeline.process(
                story=story,
                production=production,
                on_progress=on_progress,
            )
        else:
            media_result = self.media_production_pipeline.process(
                story=story,
                production=production,
            )

        character_bible = getattr(media_result, "character_bible", None)

        if not media_result.success:
            return StoryProductionResult(
                success=False,
                stage=media_result.stage,
                production=production,
                manifest=media_result.manifest,
                errors=media_result.errors,
                character_bible=character_bible,
            )

        return StoryProductionResult(
            success=True,
            stage="completed",
            production=production,
            manifest=media_result.manifest,
            errors=[],
            character_bible=character_bible,
        )
