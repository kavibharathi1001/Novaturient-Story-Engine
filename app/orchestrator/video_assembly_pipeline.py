from __future__ import annotations

import inspect
import logging

from pathlib import Path

from app.schemas.audio_asset import AudioManifest
from app.schemas.production_story import ProductionStory
from app.schemas.video_manifest import (
    VideoManifest,
    VideoSceneManifestEntry,
)
from app.services.ffmpeg_service import FFmpegService
from app.services.video_checkpoint_service import (
    VideoCheckpointError,
    VideoCheckpointService,
)
from app.services.video_scene_composer import (
    VideoSceneComposer,
)
from app.settings import Settings, get_story_format_profile


logger = logging.getLogger(__name__)


class VideoAssemblyPipeline:
    WIDTH = 1920
    HEIGHT = 1080
    FPS = 24

    RENDER_SETTINGS = {
        "width": WIDTH,
        "height": HEIGHT,
        "fps": FPS,
        "render_profile": "h264-aac-v1",
    }

    def __init__(
        self,
        ffmpeg_service: FFmpegService | None = None,
        scene_composer: VideoSceneComposer | None = None,
        output_dir: str = "data/temp/video",
        video_checkpoint_service: VideoCheckpointService | None = None,
        transition_style: str | None = None,
        transition_duration: float | None = None,
        background_music_dir: str | None = None,
        background_music_volume: float | None = None,
        story_format: str = "standard",
        short_aspect_ratio: str | None = None,
    ) -> None:
        self.ffmpeg = ffmpeg_service or FFmpegService()

        self.scene_composer = (
            scene_composer
            or VideoSceneComposer(self.ffmpeg)
        )

        self.output_dir = Path(output_dir)

        self.video_checkpoint_service = (
            video_checkpoint_service
            or VideoCheckpointService(
                root_dir="data/checkpoints/video_assets"
            )
        )
        self._transition_style = transition_style
        self._transition_duration = transition_duration
        self._background_music_dir = background_music_dir
        self._background_music_volume = background_music_volume
        profile = get_story_format_profile(
            story_format,
            short_aspect_ratio=short_aspect_ratio,
        )
        self.story_format = profile.name
        self.width = profile.width
        self.height = profile.height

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
                and Path(asset.file_path).is_file()
            )
        }

        dialogue_by_scene: dict[str, list] = {}
        for asset in audio_manifest.assets:
            if (
                asset.audio_type == "dialogue"
                and asset.status == "generated"
                and asset.file_path
                and Path(asset.file_path).is_file()
            ):
                dialogue_by_scene.setdefault(asset.scene_id, []).append(asset)

        settings = Settings()
        transition_style = (
            self._transition_style
            if self._transition_style is not None
            else settings.video_transition_style
        )
        transition_duration = (
            self._transition_duration
            if self._transition_duration is not None
            else settings.video_transition_duration
        )
        background_music_dir = (
            self._background_music_dir
            if self._background_music_dir is not None
            else settings.background_music_dir
        )
        background_music_volume = (
            self._background_music_volume
            if self._background_music_volume is not None
            else settings.background_music_volume
        )

        accepted_image_statuses = {
            "completed",
            "generated",
        }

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
        scene_durations: list[float] = []
        scene_transitions: list[str] = []

        sorted_scenes = sorted(
            story.scenes,
            key=lambda item: item.order,
        )
        scene_count = len(sorted_scenes)
        hero_indices = (
            {0, scene_count // 2, scene_count - 1}
            if scene_count > 0
            else set()
        )
        animation_provider = getattr(
            self.scene_composer,
            "animation_provider",
            None,
        )
        raw_provider_name = getattr(
            animation_provider,
            "provider_name",
            None,
        )
        animation_provider_name = (
            raw_provider_name
            if isinstance(raw_provider_name, str)
            and raw_provider_name.strip()
            else "static"
        )

        for idx, scene in enumerate(sorted_scenes):
            audio = audio_by_scene.get(scene.scene_id)
            image = image_by_scene.get(scene.scene_id)
            is_hero_scene = idx in hero_indices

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
                        width=self.width,
                        height=self.height,
                        fps=self.FPS,
                        error=(
                            "Missing generated image or narration "
                            "audio."
                        ),
                    )
                )
                continue

            try:
                dialogue_paths = [
                    Path(d.file_path)
                    for d in sorted(
                        dialogue_by_scene.get(scene.scene_id, []),
                        key=lambda item: item.asset_id,
                    )
                ]
                bgm_path = self._resolve_background_music(
                    background_music_dir,
                    getattr(scene, "music_mood", None),
                )

                effective_audio_path = audio.file_path
                if dialogue_paths or bgm_path is not None:
                    mixed_audio = self.ffmpeg.mix_scene_audio(
                        narration_path=Path(audio.file_path),
                        dialogue_paths=dialogue_paths,
                        background_music_path=bgm_path,
                        output_path=scene_dir / f"{scene.scene_id}_mixed.wav",
                        music_volume=background_music_volume,
                    )
                    effective_audio_path = str(mixed_audio)

                scene_settings = {
                    "width": self.width,
                    "height": self.height,
                    "fps": self.FPS,
                    "render_profile": self.RENDER_SETTINGS["render_profile"],
                }
                if animation_provider_name != "static":
                    scene_settings["animation_provider"] = animation_provider_name
                    scene_settings["is_hero_scene"] = is_hero_scene

                fingerprint = (
                    self.video_checkpoint_service.fingerprint_scene(
                        image_path=image.file_path,
                        audio_path=effective_audio_path,
                        settings=scene_settings,
                    )
                )

                cached_video = (
                    self.video_checkpoint_service.load_scene(
                        production_id=production_id,
                        scene_id=scene.scene_id,
                        fingerprint=fingerprint,
                    )
                )

                if cached_video:
                    video_path = cached_video

                    logger.info(
                        "Reusing cached scene video: %s",
                        scene.scene_id,
                    )

                else:
                    output_path = (
                        scene_dir
                        / f"{scene.scene_id}.mp4"
                    )

                    compose_kwargs: dict = {
                        "image_path": image.file_path,
                        "audio_path": effective_audio_path,
                        "output_path": str(output_path),
                    }
                    if (self.width, self.height) != (self.WIDTH, self.HEIGHT):
                        compose_kwargs["width"] = self.width
                        compose_kwargs["height"] = self.height
                    if self._accepts_animation_kwargs(
                        self.scene_composer.compose
                    ):
                        compose_kwargs["camera_direction"] = getattr(
                            scene, "camera_direction", ""
                        )
                        compose_kwargs["prompt"] = getattr(
                            scene, "visual_description", ""
                        )
                        compose_kwargs["is_hero_scene"] = is_hero_scene

                    video_path = (
                        self.scene_composer.compose(**compose_kwargs)
                    )

                    try:
                        self.video_checkpoint_service.save_scene(
                            production_id=production_id,
                            scene_id=scene.scene_id,
                            fingerprint=fingerprint,
                            video_path=video_path,
                        )

                    except (
                        VideoCheckpointError,
                        OSError,
                    ) as checkpoint_error:
                        logger.warning(
                            "Could not save video checkpoint "
                            "for scene %s: %s",
                            scene.scene_id,
                            checkpoint_error,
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
                        audio_path=effective_audio_path,
                        video_path=str(video_path),
                        duration_seconds=round(
                            duration,
                            3,
                        ),
                        width=self.width,
                        height=self.height,
                        fps=self.FPS,
                    )
                )

                video_paths.append(
                    str(video_path)
                )
                scene_durations.append(float(duration))
                scene_transitions.append(
                    getattr(scene, "transition", "fade") or "fade"
                )

            except Exception as exc:
                logger.exception(
                    "Scene video processing failed: %s",
                    scene.scene_id,
                )

                entries.append(
                    VideoSceneManifestEntry(
                        scene_id=scene.scene_id,
                        order=scene.order,
                        status="failed",
                        image_path=image.file_path,
                        audio_path=audio.file_path,
                        video_path=None,
                        duration_seconds=0.0,
                        width=self.width,
                        height=self.height,
                        fps=self.FPS,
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

        final_settings = {
            "render_profile": "h264-aac-final-v1",
            "scene_count": len(video_paths),
            "concatenation_method": (
                "ffmpeg-xfade"
                if transition_style == "xfade"
                else "ffmpeg-concat-copy"
            ),
        }
        if transition_style != "cut":
            final_settings["transition_style"] = transition_style
            final_settings["transition_duration"] = transition_duration

        try:
            final_fingerprint = (
                self.video_checkpoint_service.fingerprint_final(
                    scene_video_paths=video_paths,
                    settings=final_settings,
                )
            )

            cached_final = (
                self.video_checkpoint_service.load_final(
                    production_id=production_id,
                    fingerprint=final_fingerprint,
                )
            )

            if cached_final:
                final_video_path = cached_final

                logger.info(
                    "Reusing cached final video: %s",
                    final_video_path,
                )

            else:
                if transition_style == "xfade":
                    rendered_final = self.ffmpeg.concat_videos_with_xfade(
                        video_paths=video_paths,
                        durations=scene_durations,
                        transitions=scene_transitions[:-1],
                        output_path=final_path,
                        transition_duration=transition_duration,
                    )
                    final_video_path = str(rendered_final)
                else:
                    self.ffmpeg.concat_videos(
                        video_paths,
                        final_path,
                    )
                    final_video_path = str(final_path)

                try:
                    self.video_checkpoint_service.save_final(
                        production_id=production_id,
                        fingerprint=final_fingerprint,
                        video_path=final_video_path,
                    )

                except (
                    VideoCheckpointError,
                    OSError,
                ) as checkpoint_error:
                    logger.warning(
                        "Could not save final video checkpoint: %s",
                        checkpoint_error,
                    )

            total_duration = (
                self.ffmpeg.probe_duration(
                    final_video_path
                )
            )

            return VideoManifest(
                story_id=story_id,
                production_id=production_id,
                status="completed",
                scenes=entries,
                final_video_path=str(
                    final_video_path
                ),
                total_duration_seconds=round(
                    total_duration,
                    3,
                ),
            )

        except Exception as exc:
            logger.exception(
                "Final video assembly failed."
            )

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
    def _resolve_background_music(
        music_dir: str | None,
        mood: str | None,
    ) -> Path | None:
        if not music_dir:
            return None
        base = Path(music_dir)
        if not base.is_dir():
            return None

        candidates: list[str] = []
        if mood and mood.strip():
            slug = mood.strip().lower().replace(" ", "_")
            candidates.extend([f"{slug}.mp3", f"{slug}.wav"])
        candidates.extend(["default.mp3", "default.wav"])

        for name in candidates:
            candidate = base / name
            if candidate.is_file():
                return candidate
        return None

    @staticmethod
    def _accepts_animation_kwargs(fn) -> bool:
        try:
            signature = inspect.signature(fn)
        except (TypeError, ValueError):
            return False

        names = set()
        for param in signature.parameters.values():
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                return True
            names.add(param.name)

        return {"camera_direction", "prompt", "is_hero_scene"}.issubset(names)

    @staticmethod
    def _story_id(
        story: ProductionStory,
    ) -> str:
        prefix = "production_"

        if story.production_id.startswith(prefix):
            return story.production_id[len(prefix):]

        return story.production_id