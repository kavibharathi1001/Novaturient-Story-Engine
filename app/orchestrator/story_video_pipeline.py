from __future__ import annotations

from dataclasses import dataclass, field

from app.orchestrator.audio_asset_pipeline import AudioAssetPipeline
from app.orchestrator.video_assembly_pipeline import VideoAssemblyPipeline
from app.schemas.audio_asset import AudioManifest
from app.schemas.video_manifest import VideoManifest
from app.services.audio_asset_builder import AudioAssetBuilder
from app.services.audio_manifest_builder import AudioManifestBuilder
from app.services.audio_provider_factory import AudioProviderFactory
from pathlib import Path


@dataclass
class StoryVideoResult:
    success: bool
    audio_manifest: AudioManifest | None = None
    video_manifest: VideoManifest | None = None
    errors: list[str] = field(default_factory=list)


class StoryVideoPipeline:
    """Connect image generation, audio generation, and video assembly."""

    def __init__(
        self,
        media_pipeline,
        audio_provider=None,
        video_pipeline=None,
        audio_asset_builder=None,
        audio_manifest_builder=None,
    ):
        self.media_pipeline = media_pipeline

        self.audio_provider = (
            audio_provider
            if audio_provider is not None
            else AudioProviderFactory.create()
        )

        self.audio_pipeline = AudioAssetPipeline(
            self.audio_provider
        )

        self.video_pipeline = (
            video_pipeline
            if video_pipeline is not None
            else VideoAssemblyPipeline()
        )

        self.audio_asset_builder = (
            audio_asset_builder
            if audio_asset_builder is not None
            else AudioAssetBuilder()
        )

        self.audio_manifest_builder = (
            audio_manifest_builder
            if audio_manifest_builder is not None
            else AudioManifestBuilder()
        )

    def process(self, story, production) -> StoryVideoResult:
        # 1. Generate scene images.
        try:
            media_result = self.media_pipeline.process(
                story,
                production,
            )
        except Exception as exc:
            return StoryVideoResult(
                success=False,
                errors=[f"Media production failed: {exc}"],
            )

        if media_result is None:
            return StoryVideoResult(
                success=False,
                errors=["Media production returned no result."],
            )

        image_manifest = getattr(
            media_result,
            "manifest",
            None,
        )

        if image_manifest is None:
            errors = list(
                getattr(media_result, "errors", []) or []
            )
            errors.append(
                "Media production did not return an asset manifest."
            )
            return StoryVideoResult(
                success=False,
                errors=errors,
            )

        if not getattr(media_result, "success", False):
            errors = list(
                getattr(media_result, "errors", []) or []
            )
            if not errors:
                errors.append("Media generation did not complete.")
            return StoryVideoResult(
                success=False,
                errors=errors,
            )

        # Reject missing or failed image assets before audio generation.
        image_assets = getattr(image_manifest, "assets", [])

        if not image_assets:
            return StoryVideoResult(
                success=False,
                errors=["Image manifest contains no assets."],
            )

        accepted_image_statuses = {"completed", "generated"}

        failed_images = [
            asset
            for asset in image_assets
            if (
                getattr(asset, "status", None)
                not in accepted_image_statuses
                or not getattr(asset, "file_path", None)
                or not Path(asset.file_path).is_file()
            )
        ]

        if failed_images:
            return StoryVideoResult(
                success=False,
                errors=[
                    (
                        "Image manifest contains "
                        f"{len(failed_images)} missing, invalid, "
                        "or failed asset(s)."
                    )
                ],
            )

        # if failed_images:
        #     return StoryVideoResult(
        #         success=False,
        #         errors=[
        #             "Image manifest contains "
        #             f"{len(failed_images)} missing or failed asset(s)."
        #         ],
        #     )

        # 2. Build the audio plan.
        try:
            audio_specs = self.audio_asset_builder.build(
                production
            )
        except Exception as exc:
            return StoryVideoResult(
                success=False,
                errors=[f"Audio planning failed: {exc}"],
            )

        if not audio_specs:
            return StoryVideoResult(
                success=False,
                errors=["Audio planning produced no assets."],
            )

        # 3. Generate narration, dialogue, music, and sound effects.
        try:
            audio_result = self.audio_pipeline.process(
                audio_specs
            )
        except Exception as exc:
            return StoryVideoResult(
                success=False,
                errors=[f"Audio generation failed: {exc}"],
            )

        audio_manifest = self.audio_manifest_builder.build(
            story_id=self._story_id(production),
            production_id=production.production_id,
            assets=audio_result.assets,
        )

        if not audio_result.success:
            return StoryVideoResult(
                success=False,
                audio_manifest=audio_manifest,
                errors=list(audio_result.errors or [
                    "One or more audio assets failed."
                ]),
            )

        # 3.5. Reject severely under-length synthesized narration before
        #      creating a misleadingly short final video.
        narration_by_scene = {
            asset.scene_id: asset
            for asset in audio_manifest.assets
            if (
                asset.audio_type == "narration"
                and asset.status == "generated"
            )
        }
        short_narration = []
        for scene in production.scenes:
            asset = narration_by_scene.get(scene.scene_id)
            actual_seconds = getattr(asset, "duration_seconds", None)
            expected_seconds = float(scene.duration_seconds)
            if (
                actual_seconds is not None
                and expected_seconds >= 15
                and float(actual_seconds) < expected_seconds * 0.65
            ):
                short_narration.append(
                    f"{scene.scene_id}: {float(actual_seconds):.1f}s audio "
                    f"for {expected_seconds:.0f}s scene"
                )

        if short_narration:
            return StoryVideoResult(
                success=False,
                audio_manifest=audio_manifest,
                errors=[
                    "Narration audio is too short for the screenplay. "
                    "Regenerate/expand the Tamil narration before video assembly. "
                    + "; ".join(short_narration[:8])
                ],
            )

        # 4. Assemble scene videos and concatenate the final MP4.
        try:
            video_manifest = self.video_pipeline.process(
                story=production,
                audio_manifest=audio_manifest,
                image_manifest=image_manifest,
            )
        except Exception as exc:
            return StoryVideoResult(
                success=False,
                audio_manifest=audio_manifest,
                errors=[f"Video assembly failed: {exc}"],
            )

        video_success = (
            getattr(video_manifest, "status", None)
            == "completed"
            and bool(
                getattr(video_manifest, "final_video_path", None)
            )
        )

        if not video_success:
            return StoryVideoResult(
                success=False,
                audio_manifest=audio_manifest,
                video_manifest=video_manifest,
                errors=[
                    getattr(video_manifest, "error", None)
                    or "Video assembly did not produce a final MP4."
                ],
            )

        # The 8-minute production contract is 420-540 seconds. Do not
        # report a full-length production as successful if the MP4 is much
        # shorter than its declared scene durations.
        expected_seconds = sum(
            float(scene.duration_seconds)
            for scene in production.scenes
        )
        actual_seconds = float(
            getattr(video_manifest, "total_duration_seconds", 0.0) or 0.0
        )
        if expected_seconds >= 420 and actual_seconds < expected_seconds * 0.85:
            return StoryVideoResult(
                success=False,
                audio_manifest=audio_manifest,
                video_manifest=video_manifest,
                errors=[
                    f"Final MP4 is too short: {actual_seconds:.1f}s generated "
                    f"for {expected_seconds:.1f}s screenplay. "
                    "Production is not complete; expand narration and retry."
                ],
            )

        return StoryVideoResult(
            success=True,
            audio_manifest=audio_manifest,
            video_manifest=video_manifest,
        )

    @staticmethod
    def _story_id(production) -> str:
        prefix = "production_"
        production_id = production.production_id

        if production_id.startswith(prefix):
            return production_id[len(prefix):]

        return production_id