from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


ROOT = Path.cwd()
SCREENPLAY = ROOT / "app/agents/screenplay_agent.py"
VALIDATOR = ROOT / "app/agents/production_validation_agent.py"
VIDEO_PIPELINE = ROOT / "app/orchestrator/story_video_pipeline.py"


def read_required(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required project file not found: {path}")
    return path.read_text(encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly one patch anchor for {label}; found {count}. "
            "No project files have been changed."
        )
    return source.replace(old, new, 1)


def main() -> None:
    screenplay = read_required(SCREENPLAY)
    validator = read_required(VALIDATOR)
    video_pipeline = read_required(VIDEO_PIPELINE)

    # 1. Give the structured screenplay enough completion budget, and make
    #    spoken narration length an explicit scene-level requirement.
    if "MAX_COMPLETION_TOKENS = 3400" not in screenplay:
        raise RuntimeError(
            "Could not find MAX_COMPLETION_TOKENS = 3400 in screenplay_agent.py. "
            "No project files have been changed."
        )
    screenplay = screenplay.replace(
        "MAX_COMPLETION_TOKENS = 3400",
        "MAX_COMPLETION_TOKENS = 6000",
        1,
    )

    screenplay = replace_once(
        screenplay,
        "Each scene should normally be 25-35 seconds.",
        """Each scene should normally be 25-35 seconds.

NARRATION LENGTH IS A REAL AUDIO REQUIREMENT:
- Write enough natural Tamil narration for the declared scene duration.
- For scenes of 25-35 seconds, aim for approximately 40-55 whitespace-separated
  Tamil words in narration (dialogue is additional, not a substitute).
- Use complete, expressive child-friendly sentences that describe only canonical
  events, character reactions, atmosphere, and emotional detail supported by
  the story. Do not repeat sentences or add unrelated plot to inflate duration.
- A scene with a 28-second duration must not contain only one or two short
  sentences. Keep the narration detailed enough to be spoken naturally for the
  scene's duration.""",
        "main screenplay narration contract",
    )

    screenplay = replace_once(
        screenplay,
        "Most scenes should be approximately 25-30 seconds.",
        """Most scenes should be approximately 25-30 seconds.

NARRATION LENGTH:
- For every scene, write narration long enough for its declared duration.
- Estimate at least 1.5 Tamil words per second of narration, aiming for
  approximately 40-55 words for a 25-35 second scene.
- Expand descriptions, reactions, and emotional beats already supported by
  the canonical story; never invent plot or repeat filler.
- Short narration that cannot plausibly fill the scene duration is invalid.""",
        "regeneration narration contract",
    )

    # 2. Add a deterministic word-count check to the production validator.
    #    This makes short narration trigger the existing screenplay retry path.
    validator = replace_once(
        validator,
        """        self._validate_scenes(
            production,
            issues,
        )

        # ---------------------------------------------------------
        # Duration
""",
        """        self._validate_scenes(
            production,
            issues,
        )

        # Narration must be long enough to plausibly support each scene.
        self._validate_narration_lengths(
            production,
            issues,
        )

        # ---------------------------------------------------------
        # Duration
""",
        "validator call site",
    )

    validator = replace_once(
        validator,
        """    # =========================================================
    # DURATION
    # =========================================================

    def _validate_duration(
""",
        """    # =========================================================
    # NARRATION LENGTH
    # =========================================================

    def _validate_narration_lengths(
        self,
        production: ProductionStory,
        issues: list[ProductionValidationIssue],
    ) -> None:
        \"\"\"Reject screenplay scenes whose narration is far too short.

        This is a conservative word-count proxy. The final media pipeline also
        checks the actual synthesized WAV duration, because TTS speaking rate
        varies by voice and text.
        \"\"\"
        for index, scene in enumerate(production.scenes):
            # Very short fixtures and transition clips are intentionally exempt.
            if scene.duration_seconds < 15:
                continue

            word_count = len((scene.narration or "").split())
            minimum_words = math.ceil(scene.duration_seconds * 1.5)

            if word_count < minimum_words:
                issues.append(
                    ProductionValidationIssue(
                        code="NARRATION_TOO_SHORT",
                        message=(
                            f"Scene {scene.scene_id} declares "
                            f"{scene.duration_seconds}s but has only "
                            f"{word_count} narration words; aim for at least "
                            f"{minimum_words}. Expand supported story detail "
                            "without adding new plot."
                        ),
                        severity="ERROR",
                        path=f"scenes[{index}].narration",
                    )
                )

    # =========================================================
    # DURATION
    # =========================================================

    def _validate_duration(
""",
        "narration validator method",
    )

    # 3. Check actual TTS duration before assembly, then check the final MP4
    #    against the declared screenplay duration. Short media test fixtures
    #    remain valid because the full-length gate applies only to 7+ minutes.
    validator_anchor = """        # 4. Assemble scene videos and concatenate the final MP4.
        try:
"""
    video_pipeline = replace_once(
        video_pipeline,
        validator_anchor,
        """        # 3.5. Reject severely under-length synthesized narration before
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
""",
        "pre-assembly audio duration guard",
    )

    video_pipeline = replace_once(
        video_pipeline,
        """        return StoryVideoResult(
            success=True,
            audio_manifest=audio_manifest,
            video_manifest=video_manifest,
        )
""",
        """        # The 8-minute production contract is 420-540 seconds. Do not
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
""",
        "final duration acceptance gate",
    )

    # Validate all anchors before touching the project; then back up and write.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = ROOT / ".duration_fix_backups" / timestamp
    backup_dir.mkdir(parents=True, exist_ok=True)

    originals = {
        SCREENPLAY: read_required(SCREENPLAY),
        VALIDATOR: read_required(VALIDATOR),
        VIDEO_PIPELINE: read_required(VIDEO_PIPELINE),
    }
    try:
        for path, original in originals.items():
            backup = backup_dir / path.relative_to(ROOT)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        SCREENPLAY.write_text(screenplay, encoding="utf-8", newline="\n")
        VALIDATOR.write_text(validator, encoding="utf-8", newline="\n")
        VIDEO_PIPELINE.write_text(video_pipeline, encoding="utf-8", newline="\n")
    except Exception:
        for path, original in originals.items():
            path.write_text(original, encoding="utf-8", newline="\n")
        raise

    print("Kadhai Koodu duration fix applied.")
    print(f"Backups: {backup_dir}")
    print("Changed:")
    print(" - app/agents/screenplay_agent.py")
    print(" - app/agents/production_validation_agent.py")
    print(" - app/orchestrator/story_video_pipeline.py")
    print()
    print("Next run:")
    print("  python -m compileall app")
    print("  pytest -q")
    print("  pytest -v -s -m media tests/test_story_video_e2e.py")
    print()
    print("Then rerun your original CLI production command. A production that still")
    print("has under-length narration will now fail with a clear error instead of")
    print("being reported as a successful 59-second video.")


if __name__ == "__main__":
    main()
