from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.agents.character_bible_agent import CharacterBibleAgent
from app.agents.visual_consistency_agent import (
    VisualConsistencyAgent,
)
from app.orchestrator.media_asset_pipeline import (
    MediaAssetPipeline,
)
from app.schemas.asset_manifest import AssetManifest
from app.schemas.production_story import ProductionStory
from app.services.asset_manifest_builder import (
    AssetManifestBuilder,
)
from app.services.scene_asset_builder import (
    SceneAssetBuilder,
)
from app.services.scene_prompt_builder import (
    ScenePromptBuilder,
)


@dataclass
class MediaProductionResult:
    success: bool
    manifest: AssetManifest | None
    stage: str
    errors: list[str]
    character_bible: Any = None


class MediaProductionPipeline:
    """
    End-to-end media preparation and generation pipeline.

    ProductionStory
        ↓
    Character Bible
        ↓
    Visual Consistency
        ↓
    Scene Prompts
        ↓
    Asset Specifications
        ↓
    Media Generation
        ↓
    Asset Manifest
    """

    def __init__(
        self,
        character_bible_agent=None,
        visual_consistency_agent=None,
        scene_prompt_builder=None,
        scene_asset_builder=None,
        media_asset_pipeline=None,
        asset_manifest_builder=None,
        story_format: str = "standard",
    ):
        self.story_format = (story_format or "standard").strip().lower()

        self.character_bible_agent = (
            character_bible_agent
            or CharacterBibleAgent()
        )

        self.visual_consistency_agent = (
            visual_consistency_agent
            or VisualConsistencyAgent()
        )

        self.scene_prompt_builder = (
            scene_prompt_builder
            or ScenePromptBuilder()
        )

        self.scene_asset_builder = (
            scene_asset_builder
            or SceneAssetBuilder(story_format=self.story_format)
        )

        self.media_asset_pipeline = (
            media_asset_pipeline
        )

        self.asset_manifest_builder = (
            asset_manifest_builder
            or AssetManifestBuilder()
        )

    @staticmethod
    def _emit_progress(
        on_progress: Callable[[str, dict[str, Any]], None] | None,
        event: str,
        payload: dict[str, Any],
    ) -> None:
        if on_progress is not None:
            on_progress(event, payload)

    def process(
        self,
        story,
        production: ProductionStory,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> MediaProductionResult:

        if story is None:
            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="input",
                errors=["Story is required."],
            )

        if production is None:
            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="input",
                errors=[
                    "ProductionStory is required."
                ],
            )

        # ----------------------------------------------
        # Character Bible
        # ----------------------------------------------

        try:

            bible = (
                self.character_bible_agent.build(
                    story
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="character_bible",
                errors=[str(exc)],
            )

        self._emit_progress(
            on_progress,
            "character_bible_built",
            {
                "story_id": story.metadata.story_id,
                "production_id": production.production_id,
                "character_count": len(bible.characters),
            },
        )

        # ----------------------------------------------
        # Visual Consistency
        # ----------------------------------------------

        try:

            consistency = (
                self.visual_consistency_agent.validate(
                    production,
                    bible.characters,
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="visual_consistency",
                errors=[str(exc)],
            )

        if not consistency.valid:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="visual_consistency",
                errors=[
                    issue.message
                    for issue in consistency.errors
                ],
            )

        # ----------------------------------------------
        # Scene Prompts
        # ----------------------------------------------

        try:

            prompts = (
                self.scene_prompt_builder.build(
                    production,
                    bible.characters,
                    # bible.characters,
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="scene_prompts",
                errors=[str(exc)],
            )

        # ----------------------------------------------
        # Asset Specifications
        # ----------------------------------------------

        try:

            assets = (
                self.scene_asset_builder.build(
                    production,
                    prompts,
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="asset_specification",
                errors=[str(exc)],
            )

        # ----------------------------------------------
        # Media Generation
        # ----------------------------------------------

        if self.media_asset_pipeline is None:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="media_generation",
                errors=[
                    "Media asset pipeline is required."
                ],
            )

        try:

            generation = (
                self.media_asset_pipeline.process(
                    assets
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="media_generation",
                errors=[str(exc)],
            )

        # ----------------------------------------------
        # Asset Manifest
        # ----------------------------------------------

        try:

            manifest = (
                self.asset_manifest_builder.build(
                    story_id=story.metadata.story_id,
                    production=production,
                    assets=assets,
                    generated_assets=generation.assets,
                    provider_name=(
                        self._provider_name()
                    ),
                )
            )

        except Exception as exc:

            return MediaProductionResult(
                success=False,
                manifest=None,
                stage="asset_manifest",
                errors=[str(exc)],
            )

        self._emit_progress(
            on_progress,
            "images_completed",
            {
                "story_id": story.metadata.story_id,
                "production_id": production.production_id,
                "asset_count": len(manifest.assets),
                "success": generation.success,
            },
        )

        return MediaProductionResult(
            success=generation.success,
            manifest=manifest,
            stage=(
                "completed"
                if generation.success
                else "media_generation"
            ),
            errors=generation.errors,
            character_bible=bible,
        )

    def _provider_name(self) -> str:

        if self.media_asset_pipeline is None:
            return "unknown"

        provider = (
            self.media_asset_pipeline
            .image_provider
        )

        return provider.__class__.__name__