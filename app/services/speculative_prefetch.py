from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
import logging
from pathlib import Path
from typing import Any

from app.agents.character_bible_agent import CharacterBible
from app.orchestrator.audio_asset_pipeline import AudioAssetPipeline
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.schemas.audio_asset import AudioAssetSpec
from app.schemas.media_asset import SceneAssetSpec
from app.schemas.production_story import ProductionScene, ProductionStory
from app.schemas.story import CanonicalStory
from app.services.asset_checkpoint_service import AssetCheckpointService
from app.services.audio_asset_builder import AudioAssetBuilder
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.scene_prompt_builder import ScenePromptBuilder

logger = logging.getLogger(__name__)


class SpeculativeMediaPrefetcher:
    """
    Bounded background worker pool (max_workers=2) that speculatively renders
    scene images and narration audio into SHA-256 checkpoints as each
    screenplay act chunk finishes.
    """

    def __init__(
        self,
        *,
        story: CanonicalStory,
        character_bible: CharacterBible,
        global_visual_style: str = "Warm 2D Tamil storybook illustration",
        story_format: str = "standard",
        production_id: str | None = None,
        image_provider=None,
        audio_provider=None,
        image_checkpoint_service: AssetCheckpointService | None = None,
        audio_checkpoint_service: AssetCheckpointService | None = None,
        on_scene_ready: Callable[[dict[str, Any]], None] | None = None,
        max_workers: int = 2,
    ) -> None:
        self.story = story
        self.character_bible = character_bible
        self.global_visual_style = global_visual_style
        self.story_format = story_format
        self.production_id = (
            production_id or f"production_{story.metadata.story_id}"
        )
        self.image_provider = image_provider
        self.audio_provider = audio_provider
        self.image_checkpoint_service = (
            image_checkpoint_service or AssetCheckpointService()
        )
        self.audio_checkpoint_service = (
            audio_checkpoint_service
            or AssetCheckpointService(root_dir="data/checkpoints/audio_assets")
        )
        self.on_scene_ready = on_scene_ready

        self._prompt_builder = ScenePromptBuilder()
        self._asset_builder = SceneAssetBuilder(story_format=story_format)
        self._audio_builder = AudioAssetBuilder()
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, int(max_workers)),
            thread_name_prefix="speculative-prefetch",
        )
        self._futures: list[Future] = []
        self._shutdown = False

        self._image_context = (
            MediaAssetPipeline(
                image_provider=image_provider,
                checkpoint_service=self.image_checkpoint_service,
                production_id=self.production_id,
            )._provider_context()
            if image_provider is not None
            else {}
        )
        self._audio_context = (
            AudioAssetPipeline(
                audio_provider=audio_provider,
                checkpoint_service=self.audio_checkpoint_service,
            )._provider_context()
            if audio_provider is not None
            else {}
        )

    def submit_scenes(
        self,
        scenes: list[ProductionScene | dict[str, Any]],
        *,
        global_visual_style: str | None = None,
    ) -> None:
        if self._shutdown or not scenes:
            return

        parsed_scenes: list[ProductionScene] = [
            scene
            if isinstance(scene, ProductionScene)
            else ProductionScene.model_validate(scene)
            for scene in scenes
        ]

        style = global_visual_style or self.global_visual_style
        mini_production = ProductionStory(
            production_id=self.production_id,
            title=self.story.metadata.title,
            tamil_title=self.story.metadata.tamil_title or self.story.metadata.title,
            target_duration_minutes=max(
                1,
                (sum(s.duration_seconds for s in parsed_scenes) + 59) // 60,
            ),
            language="ta",
            characters=[c.character_id for c in self.character_bible.characters],
            scenes=parsed_scenes,
            global_visual_style=style,
            narration_style="Warm Tamil narration",
            music_style="Gentle",
        )

        prompts = self._prompt_builder.build(
            mini_production,
            self.character_bible.characters,
        )
        image_specs = self._asset_builder.build(mini_production, prompts)
        image_by_scene = {spec.scene_id: spec for spec in image_specs}

        audio_specs = self._audio_builder.build(mini_production)
        narration_by_scene = {
            spec.scene_id: spec
            for spec in audio_specs
            if spec.audio_type == "narration" and (spec.text or "").strip()
        }

        for scene in parsed_scenes:
            img_spec = image_by_scene.get(scene.scene_id)
            aud_spec = narration_by_scene.get(scene.scene_id)
            future = self._executor.submit(
                self._prefetch_scene,
                scene.scene_id,
                img_spec,
                aud_spec,
            )
            self._futures.append(future)

    def _prefetch_scene(
        self,
        scene_id: str,
        image_spec: SceneAssetSpec | None,
        audio_spec: AudioAssetSpec | None,
    ) -> None:
        has_image = False
        has_audio = False

        if image_spec is not None and self.image_provider is not None:
            try:
                img_path = self.image_checkpoint_service.load_asset(
                    self.production_id,
                    image_spec,
                    fingerprint_context=self._image_context,
                )
                if img_path is None:
                    img_path = self.image_provider.generate(image_spec)
                    if AssetCheckpointService.validate_asset_file(img_path):
                        self.image_checkpoint_service.save_asset(
                            self.production_id,
                            image_spec,
                            img_path,
                            fingerprint_context=self._image_context,
                        )
                has_image = bool(
                    img_path and AssetCheckpointService.validate_asset_file(img_path)
                )
            except Exception as exc:
                logger.warning(
                    "Speculative image prefetch failed for %s: %s",
                    scene_id,
                    exc,
                )

        if audio_spec is not None and self.audio_provider is not None:
            try:
                aud_path = self.audio_checkpoint_service.load_asset(
                    self.production_id,
                    audio_spec,
                    fingerprint_context=self._audio_context,
                )
                if aud_path is None:
                    aud_path = self.audio_provider.generate(audio_spec)
                    if AssetCheckpointService.validate_asset_file(aud_path):
                        self.audio_checkpoint_service.save_asset(
                            self.production_id,
                            audio_spec,
                            aud_path,
                            fingerprint_context=self._audio_context,
                        )
                has_audio = bool(
                    aud_path and Path(aud_path).is_file()
                )
            except Exception as exc:
                logger.warning(
                    "Speculative audio prefetch failed for %s: %s",
                    scene_id,
                    exc,
                )

        if self.on_scene_ready is not None:
            self.on_scene_ready(
                {
                    "scene_id": scene_id,
                    "has_image": has_image,
                    "has_audio": has_audio,
                }
            )

    def shutdown(self, wait: bool = True) -> None:
        self._shutdown = True
        self._executor.shutdown(wait=wait)
