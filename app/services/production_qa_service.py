from __future__ import annotations

from pathlib import Path
from typing import Any

from app.schemas.media_asset import SceneAssetSpec
from app.schemas.quality_report import ProductionQualityReport
from app.schemas.story import CanonicalStory
from app.services.production_repository import ProductionRecord
from app.services.visual_critic_service import VisualCriticService
from app.settings import get_story_format_profile


class ProductionQAService:
    """Computes a deterministic 5-stage Quality Assurance report from the Blackboard."""

    def evaluate(
        self,
        record: ProductionRecord,
        story: CanonicalStory | None = None,
        story_format: str | None = None,
    ) -> ProductionQualityReport:
        production = record.production
        issues: list[str] = []
        repairs: list[str] = []
        score = 100
        hard_fail = False

        # --------------------------------------------------
        # 1. Story Metrics
        # --------------------------------------------------
        story_metrics: dict[str, Any] = {
            "has_canonical_story": story is not None,
            "language": story.metadata.language if story else production.language,
            "character_count": len(story.characters) if story else len(production.characters),
            "canonical_scene_count": len(story.scenes) if story else 0,
            "rights_status": story.rights.status if story else "UNKNOWN",
        }
        if story is not None and story.rights.status == "BLOCKED":
            hard_fail = True
            score -= 40
            issues.append("RIGHTS_BLOCKED: Canonical story rights status is BLOCKED.")
            repairs.append("Supply cleared rights metadata before publishing.")

        # --------------------------------------------------
        # 2. Screenplay Metrics
        # --------------------------------------------------
        scenes = sorted(production.scenes, key=lambda s: s.order)
        scene_count = len(scenes)
        total_duration = sum(s.duration_seconds for s in scenes)
        active_format = story_format or (
            "short"
            if (
                5 <= scene_count <= 8
                and total_duration <= 180
                and production.target_duration_minutes <= 3
            )
            else "standard"
        )
        profile = get_story_format_profile(active_format)
        scene_count_valid = profile.min_scenes <= scene_count <= profile.max_scenes
        duration_valid = profile.min_duration <= total_duration <= profile.max_duration

        short_narration_scene_ids: list[str] = []
        compliant_word_scenes = 0
        for scene in scenes:
            if scene.duration_seconds < 15:
                compliant_word_scenes += 1
                continue
            min_words = (scene.duration_seconds * 3 + 1) // 2
            actual_words = len((scene.narration or "").split())
            if actual_words >= min_words:
                compliant_word_scenes += 1
            else:
                short_narration_scene_ids.append(scene.scene_id)
                issues.append(
                    f"NARRATION_TOO_SHORT ({scene.scene_id}): "
                    f"{actual_words}/{min_words} Tamil words for {scene.duration_seconds}s."
                )
                repairs.append(
                    f"Expand Tamil narration in {scene.scene_id} to at least {min_words} words."
                )

        narration_compliance = (
            round(compliant_word_scenes / scene_count, 3)
            if scene_count > 0
            else 0.0
        )

        if not scene_count_valid:
            hard_fail = True
            score -= 25
            issues.append(
                f"SCENE_COUNT_OUT_OF_RANGE: {scene_count} scenes "
                f"(expected {profile.min_scenes}-{profile.max_scenes})."
            )
            repairs.append(
                f"Re-plan screenplay to {profile.min_scenes}-{profile.max_scenes} "
                f"scenes (target {profile.target_scenes})."
            )

        if not duration_valid:
            hard_fail = True
            score -= 20
            issues.append(
                f"DURATION_OUT_OF_RANGE: {total_duration}s total "
                f"(expected {profile.min_duration}-{profile.max_duration}s)."
            )
            repairs.append(
                f"Adjust scene durations or expand beats to "
                f"{profile.min_duration}-{profile.max_duration}s total."
            )

        if short_narration_scene_ids:
            hard_fail = True
            score -= min(30, 5 * len(short_narration_scene_ids))

        screenplay_metrics: dict[str, Any] = {
            "scene_count": scene_count,
            "total_duration_seconds": total_duration,
            "scene_count_valid": scene_count_valid,
            "duration_valid": duration_valid,
            "short_narration_scene_ids": short_narration_scene_ids,
            "narration_word_compliance_ratio": narration_compliance,
        }

        # --------------------------------------------------
        # 3. Visual Metrics
        # --------------------------------------------------
        bible = record.character_bible
        img_manifest = record.image_manifest
        has_bible = bible is not None
        bible_count = len(bible.characters) if bible else 0

        if img_manifest is not None:
            completed_imgs = [
                a for a in img_manifest.assets if a.status in {"completed", "generated"}
            ]
            failed_imgs = [
                a.scene_id for a in img_manifest.assets if a.status not in {"completed", "generated"}
            ]
            # Check scene prompt/spec coverage (AssetManifestEntry stores prompt).
            non_empty_prompts = sum(1 for a in img_manifest.assets if (a.prompt or "").strip())
            critic = VisualCriticService()
            critic_scores: list[int] = []
            for a in completed_imgs:
                if a.file_path and Path(a.file_path).is_file():
                    spec = SceneAssetSpec(
                        asset_id=a.asset_id,
                        scene_id=a.scene_id,
                        asset_type="image",
                        prompt=a.prompt or "scene",
                        character_ids=list(a.character_ids or []),
                        width=a.width,
                        height=a.height,
                        aspect_ratio=a.aspect_ratio,
                        visual_style=production.global_visual_style,
                    )
                    critique = critic.evaluate_scene_image(
                        Path(a.file_path),
                        spec,
                        bible.characters if bible else None,
                    )
                    critic_scores.append(critique.continuity_score)
                    if not critique.passed:
                        issues.extend(
                            f"VISUAL_CRITIC ({a.scene_id}): {msg}"
                            for msg in critique.issues
                        )
                        repairs.append(
                            f"Re-render {a.scene_id} to resolve visual critic issue."
                        )
            visual_continuity_score = (
                round(sum(critic_scores) / len(critic_scores))
                if critic_scores
                else (100 if completed_imgs and not failed_imgs else None)
            )
            prompt_coverage = (
                round(non_empty_prompts / len(img_manifest.assets), 3)
                if img_manifest.assets
                else 0.0
            )
            if failed_imgs:
                hard_fail = True
                score -= min(25, 5 * len(failed_imgs))
                issues.append(
                    f"FAILED_IMAGES: {len(failed_imgs)} scene image(s) failed: {', '.join(failed_imgs)}."
                )
                repairs.append(
                    f"Re-render failed scene image(s): {', '.join(failed_imgs)}."
                )
        else:
            completed_imgs = []
            failed_imgs = []
            prompt_coverage = 0.0
            visual_continuity_score = None
            score -= 10
            issues.append("IMAGE_MANIFEST_MISSING: Scene images have not been rendered yet.")
            repairs.append("Run media render to generate scene illustrations.")

        if not has_bible:
            score -= 5
            issues.append("CHARACTER_BIBLE_MISSING: Character Bible has not been built yet.")

        visual_metrics: dict[str, Any] = {
            "has_character_bible": has_bible,
            "character_bible_count": bible_count,
            "expected_image_count": scene_count,
            "completed_image_count": len(completed_imgs),
            "failed_image_scene_ids": failed_imgs,
            "prompt_coverage_ratio": prompt_coverage,
            "visual_continuity_score": visual_continuity_score,
        }

        # --------------------------------------------------
        # 4. Audio Metrics
        # --------------------------------------------------
        audio_manifest = record.audio_manifest
        under_length_audio_scene_ids: list[str] = []
        if audio_manifest is not None:
            narration_assets = [
                a for a in audio_manifest.assets
                if a.audio_type == "narration" and a.status == "generated"
            ]
            dialogue_assets = [
                a for a in audio_manifest.assets
                if a.audio_type == "dialogue" and a.status == "generated"
            ]
            skipped_assets = [
                a for a in audio_manifest.assets if a.status == "skipped"
            ]
            failed_audio = [
                a for a in audio_manifest.assets if a.status == "failed"
            ]

            narration_by_scene = {a.scene_id: a for a in narration_assets}
            ratios: list[float] = []
            for scene in scenes:
                asset = narration_by_scene.get(scene.scene_id)
                if asset and asset.duration_seconds is not None and scene.duration_seconds > 0:
                    ratio = float(asset.duration_seconds) / float(scene.duration_seconds)
                    ratios.append(ratio)
                    if scene.duration_seconds >= 15 and ratio < 0.65:
                        under_length_audio_scene_ids.append(scene.scene_id)
                        issues.append(
                            f"AUDIO_UNDER_LENGTH ({scene.scene_id}): "
                            f"{asset.duration_seconds:.1f}s audio for {scene.duration_seconds}s scene."
                        )
                        repairs.append(
                            f"Expand narration in {scene.scene_id} and re-assemble video."
                        )

            avg_sync = round(sum(ratios) / len(ratios), 3) if ratios else 0.0
            if failed_audio:
                hard_fail = True
                score -= min(20, 5 * len(failed_audio))
                issues.append(
                    f"FAILED_AUDIO: {len(failed_audio)} audio asset(s) failed synthesis."
                )
            if under_length_audio_scene_ids:
                hard_fail = True
                score -= min(20, 5 * len(under_length_audio_scene_ids))

            audio_metrics: dict[str, Any] = {
                "has_audio_manifest": True,
                "narration_generated_count": len(narration_assets),
                "dialogue_generated_count": len(dialogue_assets),
                "skipped_non_speech_count": len(skipped_assets),
                "failed_audio_count": len(failed_audio),
                "under_length_audio_scene_ids": under_length_audio_scene_ids,
                "average_sync_ratio": avg_sync,
            }
        else:
            score -= 10
            issues.append("AUDIO_MANIFEST_MISSING: Narration audio has not been synthesized yet.")
            repairs.append("Run video assembly to synthesize Tamil narration audio.")
            audio_metrics = {
                "has_audio_manifest": False,
                "narration_generated_count": 0,
                "dialogue_generated_count": 0,
                "skipped_non_speech_count": 0,
                "failed_audio_count": 0,
                "under_length_audio_scene_ids": [],
                "average_sync_ratio": 0.0,
            }

        # --------------------------------------------------
        # 5. Video Metrics
        # --------------------------------------------------
        video_manifest = record.video_manifest
        if video_manifest is not None:
            assembled_scenes = [
                s for s in video_manifest.scenes if s.status == "generated"
            ]
            failed_video_scenes = [
                s.scene_id for s in video_manifest.scenes if s.status != "generated"
            ]
            has_final = bool(video_manifest.final_video_path)
            final_duration = float(video_manifest.total_duration_seconds or 0.0)
            duration_ratio = (
                round(final_duration / float(total_duration), 3)
                if total_duration > 0
                else 0.0
            )

            if failed_video_scenes:
                hard_fail = True
                score -= min(25, 5 * len(failed_video_scenes))
                issues.append(
                    f"FAILED_VIDEO_SCENES: {', '.join(failed_video_scenes)}."
                )
            if not has_final:
                hard_fail = True
                score -= 20
                issues.append("FINAL_VIDEO_MISSING: Final MP4 path is empty.")
                repairs.append("Re-run video assembly to build final MP4.")
            elif total_duration >= 420 and duration_ratio < 0.85:
                hard_fail = True
                score -= 15
                issues.append(
                    f"FINAL_VIDEO_UNDER_LENGTH: {final_duration:.1f}s vs {total_duration}s target."
                )

            video_metrics: dict[str, Any] = {
                "has_video_manifest": True,
                "assembled_scene_count": len(assembled_scenes),
                "failed_video_scene_ids": failed_video_scenes,
                "has_final_video": has_final,
                "final_video_duration_seconds": final_duration,
                "duration_ratio": duration_ratio,
            }
        else:
            score -= 10
            issues.append("VIDEO_NOT_ASSEMBLED: Final MP4 has not been assembled yet.")
            repairs.append("Click Assemble Video to produce the final MP4.")
            video_metrics = {
                "has_video_manifest": False,
                "assembled_scene_count": 0,
                "failed_video_scene_ids": [],
                "has_final_video": False,
                "final_video_duration_seconds": 0.0,
                "duration_ratio": 0.0,
            }

        clamped_score = max(0, min(100, score))
        if hard_fail or clamped_score < 60:
            status = "FAIL"
        elif clamped_score >= 85 and not issues:
            status = "PASS"
        else:
            status = "WARN"

        return ProductionQualityReport(
            production_id=record.production_id,
            story_id=record.story_id,
            quality_score=clamped_score,
            status=status,
            story_metrics=story_metrics,
            screenplay_metrics=screenplay_metrics,
            visual_metrics=visual_metrics,
            audio_metrics=audio_metrics,
            video_metrics=video_metrics,
            issues=issues,
            recommended_repairs=list(dict.fromkeys(repairs)),
        )
