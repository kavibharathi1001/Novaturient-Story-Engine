from __future__ import annotations

import math
from pathlib import Path

from app.schemas.audio_asset import AudioManifest
from app.schemas.production_story import ProductionStory
from app.schemas.video_manifest import (
    VideoManifest,
    VideoSceneManifestEntry,
)
from app.services.ffmpeg_service import FFmpegService
from app.services.video_scene_composer import (
    VideoSceneComposer,
)


class VideoAssemblyPipeline:
    def __init__(
        self,
        ffmpeg_service: FFmpegService | None = None,
        scene_composer: VideoSceneComposer | None = None,
        output_dir: str = "data/temp/video",
    ) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()

        self.scene_composer = (
            scene_composer
            or VideoSceneComposer(self.ffmpeg)
        )

        self.output_dir = Path(output_dir)

    def process(
        self,
        story: ProductionStory,
        audio_manifest: AudioManifest,
        image_manifest,
    ) -> VideoManifest:
        story_id = self._story_id(story)
        production_id = story.production_id

        scene_dir = (
            self.output_dir
            / production_id
            / "scenes"
        )

        final_dir = (
            self.output_dir
            / production_id
            / "final"
        )

        scene_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        final_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        audio_by_scene = {
            asset.scene_id: asset
            for asset in audio_manifest.assets
            if (
                asset.audio_type == "narration"
                and asset.status == "generated"
                and asset.file_path
            )
        }

        accepted_image_statuses = {"completed", "generated"}

        image_by_scene = {
            asset.scene_id: asset
            for asset in image_manifest.assets
            if (
                asset.status in accepted_image_statuses
                and asset.file_path
                and Path(asset.file_path).is_file()
            )
        }

        entries = []
        video_paths = []

        for scene in sorted(
            story.scenes,
            key=lambda item: item.order,
        ):
            audio = audio_by_scene.get(scene.scene_id)
            image = image_by_scene.get(scene.scene_id)

            if not audio or not image:
                entries.append(
                    VideoSceneManifestEntry(
                        scene_id=scene.scene_id,
                        order=scene.order,
                        status="failed",
                        image_path=(
                            image.file_path
                            if image
                            else ""
                        ),
                        audio_path=(
                            audio.file_path
                            if audio
                            else None
                        ),
                        video_path=None,
                        duration_seconds=0.0,
                        width=1920,
                        height=1080,
                        fps=24,
                        error=(
                            "Missing generated image or narration "
                            "audio."
                        ),
                    )
                )
                continue

            output_path = (
                scene_dir
                / f"{scene.scene_id}.mp4"
            )

            try:
                video_path = self.scene_composer.compose(
                    image_path=image.file_path,
                    audio_path=audio.file_path,
                    output_path=str(output_path),
                )

                duration = self.ffmpeg.probe_duration(
                    video_path
                )

                entries.append(
                    VideoSceneManifestEntry(
                        scene_id=scene.scene_id,
                        order=scene.order,
                        status="generated",
                        image_path=image.file_path,
                        audio_path=audio.file_path,
                        video_path=video_path,
                        duration_seconds=round(
                            duration,
                            3,
                        ),
                        width=1920,
                        height=1080,
                        fps=24,
                    )
                )

                video_paths.append(video_path)

            except Exception as exc:
                entries.append(
                    VideoSceneManifestEntry(
                        scene_id=scene.scene_id,
                        order=scene.order,
                        status="failed",
                        image_path=image.file_path,
                        audio_path=audio.file_path,
                        video_path=None,
                        duration_seconds=0.0,
                        width=1920,
                        height=1080,
                        fps=24,
                        error=str(exc),
                    )
                )

        failed = [
            entry
            for entry in entries
            if entry.status == "failed"
        ]

        if failed:
            return VideoManifest(
                story_id=story_id,
                production_id=production_id,
                status="failed",
                scenes=entries,
                total_duration_seconds=round(
                    sum(
                        entry.duration_seconds
                        for entry in entries
                    ),
                    3,
                ),
                error=(
                    f"{len(failed)} scene(s) failed."
                ),
            )

        final_path = (
            final_dir
            / f"{story_id}_final.mp4"
        )

        try:
            self.ffmpeg.concat_videos(
                video_paths,
                final_path,
            )

            total_duration = (
                self.ffmpeg.probe_duration(final_path)
            )

            return VideoManifest(
                story_id=story_id,
                production_id=production_id,
                status="completed",
                scenes=entries,
                final_video_path=str(
                    final_path
                ),
                total_duration_seconds=round(
                    total_duration,
                    3,
                ),
            )

        except Exception as exc:
            return VideoManifest(
                story_id=story_id,
                production_id=production_id,
                status="failed",
                scenes=entries,
                total_duration_seconds=round(
                    sum(
                        entry.duration_seconds
                        for entry in entries
                    ),
                    3,
                ),
                error=str(exc),
            )

    @staticmethod
    def _story_id(
        story: ProductionStory,
    ) -> str:
        prefix = "production_"

        if story.production_id.startswith(prefix):
            return story.production_id[len(prefix):]

        return story.production_id