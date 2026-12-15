from dataclasses import dataclass

from app.orchestrator.production_pipeline import ProductionPipeline
from app.orchestrator.media_production_pipeline import MediaProductionPipeline
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline

from app.agents.character_bible_agent import CharacterBibleAgent
from app.services.visual_consistency_agent import VisualConsistencyAgent
from app.services.scene_prompt_builder import ScenePromptBuilder
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.image_provider_factory import ImageProviderFactory
from app.services.asset_manifest_builder import AssetManifestBuilder


@dataclass
class StoryProductionResult:
    success: bool
    stage: str
    production: object | None
    manifest: object | None
    errors: list[str]


class StoryProductionOrchestrator:
    """
    End-to-end production boundary.

    Flow:

        CanonicalStory
            ↓
        ProductionPipeline
            ↓
        Validated ProductionStory
            ↓
        MediaProductionPipeline
            ↓
        AssetManifest
    """

    def __init__(
        self,
        production_pipeline=None,
        media_production_pipeline=None,
    ):
        self.production_pipeline = (
            production_pipeline or ProductionPipeline()
        )

        self.media_production_pipeline = (
            media_production_pipeline
            or self._create_media_production_pipeline()
        )

    @staticmethod
    def _create_media_production_pipeline():
        media_pipeline = MediaAssetPipeline(
            image_provider=ImageProviderFactory.create()
        )

        return MediaProductionPipeline(
            character_bible_agent=CharacterBibleAgent(),
            visual_consistency_agent=VisualConsistencyAgent(),
            scene_prompt_builder=ScenePromptBuilder(),
            scene_asset_builder=SceneAssetBuilder(),
            media_asset_pipeline=media_pipeline,
            asset_manifest_builder=AssetManifestBuilder(),
        )

    def process(self, story) -> StoryProductionResult:
        if story is None:
            return StoryProductionResult(
                success=False,
                stage="input",
                production=None,
                manifest=None,
                errors=["CanonicalStory is required."],
            )

        # --------------------------------------------------
        # Stage 1 — Production
        # --------------------------------------------------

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

        # --------------------------------------------------
        # Stage 2 — Media Production
        # --------------------------------------------------

        media_result = self.media_production_pipeline.process(
            story=story,
            production=production_result.production,
        )

        if not media_result.success:
            return StoryProductionResult(
                success=False,
                stage=media_result.stage,
                production=production_result.production,
                manifest=media_result.manifest,
                errors=media_result.errors,
            )

        # --------------------------------------------------
        # Completed
        # --------------------------------------------------

        return StoryProductionResult(
            success=True,
            stage="completed",
            production=production_result.production,
            manifest=media_result.manifest,
            errors=[],
        )