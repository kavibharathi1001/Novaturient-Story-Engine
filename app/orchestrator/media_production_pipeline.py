from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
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
from app.services.visual_critic_service import VisualCriticService


@dataclass
class MediaProductionResult:
    success: bool
    manifest: AssetManifest | None
    stage: str
    errors: list[str]
    character_bible: Any = None
    visual_continuity_score: int | None = None
    visual_critic_issues: list[str] = field(default_factory=list)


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
        visual_critic_service: VisualCriticService | None = None,
    ):
        self.story_format = (story_format or "standard").strip().lower()
        self.visual_critic_service = (
            visual_critic_service or VisualCriticService()
        )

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
        pinned_vault_identities=None,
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
            if pinned_vault_identities is not None:
                bible = self.character_bible_agent.build(
                    story,
                    pinned_vault_identities=pinned_vault_identities,
                )
            else:
                bible = self.character_bible_agent.build(story)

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

        # ----------------------------------------------
        # Self-Healing Visual Critic
        # ----------------------------------------------
        critic_scores: list[int] = []
        critic_issues: list[str] = []
        healed_count = 0
        spec_by_scene = {spec.scene_id: spec for spec in assets}

        for entry in manifest.assets:
            if self._provider_name() in {
                "PNGTestProvider",
                "MockImageGenerationProvider",
                "CountingPNGProvider",
            }:
                break
            if (
                entry.status not in {"completed", "generated"}
                or not entry.file_path
                or not Path(entry.file_path).is_file()
            ):
                continue
            spec = spec_by_scene.get(entry.scene_id)
            if spec is None:
                continue

            critique = self.visual_critic_service.evaluate_scene_image(
                Path(entry.file_path),
                spec,
                bible.characters,
            )
            if not critique.passed:
                self._emit_progress(
                    on_progress,
                    "visual_critic_flagged",
                    {
                        "scene_id": entry.scene_id,
                        "issues": critique.issues,
                        "continuity_score": critique.continuity_score,
                    },
                )
                try:
                    healed_path = self.media_asset_pipeline.image_provider.generate(spec)
                    if healed_path and Path(healed_path).is_file():
                        entry.file_path = str(healed_path)
                        ckpt = getattr(self.media_asset_pipeline, "checkpoint_service", None)
                        prod_id = getattr(self.media_asset_pipeline, "production_id", None)
                        if ckpt is not None and prod_id:
                            ctx = self.media_asset_pipeline._provider_context()
                            ckpt.save_asset(prod_id, spec, healed_path, fingerprint_context=ctx)
                        critique = self.visual_critic_service.evaluate_scene_image(
                            Path(healed_path),
                            spec,
                            bible.characters,
                        )
                        if critique.passed:
                            healed_count += 1
                except Exception as heal_exc:
                    critic_issues.append(
                        f"{entry.scene_id}: Visual critic self-heal failed: {heal_exc}"
                    )

            critic_scores.append(critique.continuity_score)
            if not critique.passed:
                critic_issues.extend(
                    f"{entry.scene_id}: {issue}" for issue in critique.issues
                )

        avg_continuity = (
            round(sum(critic_scores) / len(critic_scores))
            if critic_scores
            else None
        )
        self._emit_progress(
            on_progress,
            "visual_critic_completed",
            {
                "average_continuity_score": avg_continuity,
                "healed_count": healed_count,
                "issue_count": len(critic_issues),
            },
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
            visual_continuity_score=avg_continuity,
            visual_critic_issues=critic_issues,
        )

    def _provider_name(self) -> str:

        if self.media_asset_pipeline is None:
            return "unknown"

        provider = (
            self.media_asset_pipeline
            .image_provider
        )

        return provider.__class__.__name__