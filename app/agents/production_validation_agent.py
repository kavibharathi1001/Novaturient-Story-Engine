import math

from dataclasses import dataclass, field

from app.schemas.production_story import ProductionStory
from app.schemas.story import CanonicalStory
from app.settings import StoryFormatProfile, get_story_format_profile

@dataclass
class ProductionValidationIssue:
    code: str
    message: str
    severity: str = "ERROR"
    path: str | None = None


@dataclass
class ProductionValidationResult:
    valid: bool
    issues: list[ProductionValidationIssue] = field(
        default_factory=list
    )

    @property
    def errors(self):
        return [
            issue
            for issue in self.issues
            if issue.severity == "ERROR"
        ]

    @property
    def warnings(self):
        return [
            issue
            for issue in self.issues
            if issue.severity == "WARNING"
        ]


class ProductionValidationAgent:

    def __init__(self, story_format: str = "standard") -> None:
        self.story_format = (story_format or "standard").strip().lower()

    def validate(
        self,
        production: ProductionStory,
        canonical_story: CanonicalStory,
        story_format: str | None = None,
    ) -> ProductionValidationResult:

        profile = get_story_format_profile(story_format or self.story_format)
        issues: list[ProductionValidationIssue] = []

        # ---------------------------------------------------------
        # Identity
        # ---------------------------------------------------------

        self._validate_identity(
            production,
            issues,
        )

        # ---------------------------------------------------------
        # Scenes
        # ---------------------------------------------------------

        self._validate_scenes(
            production,
            issues,
            profile=profile,
        )

        # Narration must be long enough to plausibly support each scene.
        self._validate_narration_lengths(
            production,
            issues,
        )

        # ---------------------------------------------------------
        # Duration
        # ---------------------------------------------------------

        self._validate_duration(
            production,
            issues,
            profile=profile,
        )

        # ---------------------------------------------------------
        # Characters
        # ---------------------------------------------------------

        self._validate_characters(
            production,
            canonical_story,
            issues,
        )

        # ---------------------------------------------------------
        # Final result
        # ---------------------------------------------------------

        return ProductionValidationResult(
            valid=not any(
                issue.severity == "ERROR"
                for issue in issues
            ),
            issues=issues,
        )

    # =========================================================
    # IDENTITY
    # =========================================================

    def _validate_identity(
        self,
        production,
        issues,
    ) -> None:

        if not production.production_id.strip():
            issues.append(
                ProductionValidationIssue(
                    code="EMPTY_PRODUCTION_ID",
                    message=(
                        "Production ID cannot be empty."
                    ),
                    severity="ERROR",
                    path="production_id",
                )
            )

        if production.language != "ta":
            issues.append(
                ProductionValidationIssue(
                    code="INVALID_LANGUAGE",
                    message=(
                        "Production screenplay must "
                        "be in Tamil."
                    ),
                    severity="ERROR",
                    path="language",
                )
            )

        # Duration is validated from actual scene durations
        # inside _validate_duration().
        #
    # Do NOT validate a hard-coded 10/15 minute range here.

    # =========================================================
    # SCENES
    # =========================================================

    def _validate_scenes(
        self,
        production,
        issues,
        profile: StoryFormatProfile | None = None,
    ) -> None:
        profile = profile or get_story_format_profile(self.story_format)

        if not production.scenes:

            issues.append(
                ProductionValidationIssue(
                    code="NO_PRODUCTION_SCENES",
                    message=(
                        "Production screenplay must "
                        "contain scenes."
                    ),
                    severity="ERROR",
                    path="scenes",
                )
            )

            return

        scene_count = len(
            production.scenes
        )

        # =========================================================
        # FORMAT PRODUCTION CONTRACT
        # =========================================================

        if scene_count < profile.min_scenes:

            issues.append(
                ProductionValidationIssue(
                    code="TOO_FEW_SCENES",
                    message=(
                        "Production screenplay must "
                        f"contain at least {profile.min_scenes} scenes."
                    ),
                    severity="ERROR",
                    path="scenes",
                )
            )

        elif scene_count > profile.max_scenes:

            issues.append(
                ProductionValidationIssue(
                    code="TOO_MANY_SCENES",
                    message=(
                        "Production screenplay must "
                        f"contain no more than {profile.max_scenes} scenes."
                    ),
                    severity="ERROR",
                    path="scenes",
                )
            )

        # ---------------------------------------------------------
        # Scene order and IDs
        # ---------------------------------------------------------

        expected_order = 1
        scene_ids: set[str] = set()

        for index, scene in enumerate(
            production.scenes
        ):

            # -----------------------------------------------------
            # Duplicate scene ID
            # -----------------------------------------------------

            if scene.scene_id in scene_ids:

                issues.append(
                    ProductionValidationIssue(
                        code="DUPLICATE_SCENE_ID",
                        message=(
                            "Duplicate production "
                            f"scene ID: {scene.scene_id}"
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}].scene_id"
                        ),
                    )
                )

            scene_ids.add(
                scene.scene_id
            )

            # -----------------------------------------------------
            # Scene order
            # -----------------------------------------------------

            if scene.order != expected_order:

                issues.append(
                    ProductionValidationIssue(
                        code="INVALID_SCENE_ORDER",
                        message=(
                            f"Expected scene order "
                            f"{expected_order}, "
                            f"received {scene.order}."
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}].order"
                        ),
                    )
                )

            expected_order += 1

            # -----------------------------------------------------
            # Duration
            # -----------------------------------------------------

            if scene.duration_seconds <= 0:

                issues.append(
                    ProductionValidationIssue(
                        code="INVALID_SCENE_DURATION",
                        message=(
                            "Scene duration must "
                            "be greater than zero."
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}]"
                            ".duration_seconds"
                        ),
                    )
                )

            # -----------------------------------------------------
            # Narration
            # -----------------------------------------------------

            if not scene.narration.strip():

                issues.append(
                    ProductionValidationIssue(
                        code="EMPTY_NARRATION",
                        message=(
                            "Production scene narration "
                            "cannot be empty."
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}]"
                            ".narration"
                        ),
                    )
                )

    # =========================================================
    # NARRATION LENGTH
    # =========================================================

    def _validate_narration_lengths(
        self,
        production: ProductionStory,
        issues: list[ProductionValidationIssue],
    ) -> None:
        """Reject screenplay scenes whose narration is far too short.

        This is a conservative word-count proxy. The final media pipeline also
        checks the actual synthesized WAV duration, because TTS speaking rate
        varies by voice and text.
        """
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
        self,
        production: ProductionStory,
        issues: list[ProductionValidationIssue],
        profile: StoryFormatProfile | None = None,
    ) -> None:
        profile = profile or get_story_format_profile(self.story_format)

        total_seconds = sum(
            scene.duration_seconds
            for scene in production.scenes
        )

        minimum_seconds = profile.min_duration
        target_seconds = 480 if profile.name == "standard" else profile.target_duration
        maximum_seconds = profile.max_duration

        # ---------------------------------------------------------
        # Minimum
        # ---------------------------------------------------------

        if total_seconds < minimum_seconds:

            issues.append(
                ProductionValidationIssue(
                    code="TOTAL_DURATION_TOO_SHORT",
                    message=(
                        f"Production screenplay totals "
                        f"{total_seconds} seconds. "
                        f"Minimum required is "
                        f"{minimum_seconds} seconds."
                    ),
                    severity="ERROR",
                    path="scenes",
                )
            )

        # ---------------------------------------------------------
        # Maximum
        # ---------------------------------------------------------

        elif total_seconds > maximum_seconds:

            issues.append(
                ProductionValidationIssue(
                    code="TOTAL_DURATION_TOO_LONG",
                    message=(
                        f"Production screenplay totals "
                        f"{total_seconds} seconds. "
                        f"Maximum allowed is "
                        f"{maximum_seconds} seconds."
                    ),
                    severity="ERROR",
                    path="scenes",
                )
            )

        # ---------------------------------------------------------
        # Deterministic target duration
        # ---------------------------------------------------------

        calculated_minutes = (
            total_seconds + 59
        ) // 60

        if (
            production.target_duration_minutes
            != calculated_minutes
        ):

            issues.append(
                ProductionValidationIssue(
                    code="TARGET_DURATION_MISMATCH",
                    message=(
                        f"Target duration is "
                        f"{production.target_duration_minutes} "
                        f"minutes, but scenes total "
                        f"{total_seconds} seconds "
                        f"({calculated_minutes} minutes)."
                    ),
                    severity="ERROR",
                    path="target_duration_minutes",
                )
            )

        # ---------------------------------------------------------
        # Target drift
        #
        # Warning only.
        # 480 seconds is preferred, but 420-540 is valid.
        # ---------------------------------------------------------

        if abs(
            total_seconds - target_seconds
        ) > 30:

            issues.append(
                ProductionValidationIssue(
                    code="DURATION_TARGET_DRIFT",
                    message=(
                        f"Production screenplay totals "
                        f"{total_seconds} seconds. "
                        f"Target is approximately "
                        f"{target_seconds} seconds."
                    ),
                    severity="WARNING",
                    path="scenes",
                )
            )

    # =========================================================
    # CHARACTERS
    # =========================================================

    def _validate_characters(
        self,
        production: ProductionStory,
        canonical_story: CanonicalStory,
        issues: list[ProductionValidationIssue],
    ) -> None:

        valid_character_ids = {
            character.character_id
            for character in canonical_story.characters
        }

        for scene in production.scenes:
            for character_id in scene.characters:

                if character_id not in valid_character_ids:
                    issues.append(
                        ProductionValidationIssue(
                            code="UNKNOWN_CHARACTER",
                            message=(
                                "Scene references unknown character: "
                                f"{character_id}"
                            ),
                            severity="ERROR",
                            path=f"scenes[{scene.order}].characters",
                        )
                    )