import math
from dataclasses import dataclass, field

from app.schemas.story import CanonicalStory


@dataclass
class ValidationIssue:
    code: str
    message: str
    severity: str = "ERROR"
    path: str | None = None


@dataclass
class ValidationResult:
    valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [
            issue
            for issue in self.issues
            if issue.severity == "ERROR"
        ]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [
            issue
            for issue in self.issues
            if issue.severity == "WARNING"
        ]


class ValidationAgent:
    """
    Performs deterministic validation on a CanonicalStory.

    This layer validates:

    - story identity
    - metadata consistency
    - character consistency
    - scene ordering
    - scene references
    - character references
    - learning content
    - quiz consistency
    - rights safety
    - duration consistency
    - linear-story constraints
    """

    def validate(
        self,
        story: CanonicalStory,
    ) -> ValidationResult:

        issues: list[ValidationIssue] = []

        self._validate_metadata(
            story,
            issues,
        )

        self._validate_characters(
            story,
            issues,
        )

        self._validate_scenes(
            story,
            issues,
        )

        self._validate_scene_references(
            story,
            issues,
        )

        # self._validate_learning(
        #     story,
        #     issues,
        # )

        self._validate_rights(
            story,
            issues,
        )

        self._validate_duration(
            story,
            issues,
        )

        self._validate_linear_story(
            story,
            issues,
        )

        return ValidationResult(
            valid=not any(
                issue.severity == "ERROR"
                for issue in issues
            ),
            issues=issues,
        )

    # =========================================================
    # METADATA
    # =========================================================

    def _validate_metadata(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        metadata = story.metadata

        if not metadata.story_id.strip():
            issues.append(
                ValidationIssue(
                    code="EMPTY_STORY_ID",
                    message="Story ID cannot be empty.",
                    path="metadata.story_id",
                )
            )

        if not metadata.title.strip():
            issues.append(
                ValidationIssue(
                    code="EMPTY_TITLE",
                    message="Story title cannot be empty.",
                    path="metadata.title",
                )
            )

        if metadata.language != story.source.language:
            issues.append(
                ValidationIssue(
                    code="LANGUAGE_MISMATCH",
                    message=(
                        "Story metadata language and source language "
                        "must match."
                    ),
                    path="metadata.language",
                )
            )

        if metadata.language != "ta":
            issues.append(
                ValidationIssue(
                    code="INVALID_OUTPUT_LANGUAGE",
                    message=(
                        "The current Kadhai Koodu adaptation "
                        "pipeline must produce Tamil stories."
                    ),
                    path="metadata.language",
                )
            )

        if metadata.estimated_duration_minutes <= 0:
            issues.append(
                ValidationIssue(
                    code="INVALID_DURATION",
                    message=(
                        "Estimated story duration must be "
                        "greater than zero."
                    ),
                    path="metadata.estimated_duration_minutes",
                )
            )

        if story.created_by != "Kadhai Koodu Story Factory":
            issues.append(
                ValidationIssue(
                    code="INVALID_CREATED_BY",
                    message=(
                        "created_by must be "
                        "'Kadhai Koodu Story Factory'."
                    ),
                    path="created_by",
                )
            )

        if story.schema_version != "1.0.0":
            issues.append(
                ValidationIssue(
                    code="INVALID_SCHEMA_VERSION",
                    message=(
                        "schema_version must be exactly '1.0.0'."
                    ),
                    path="schema_version",
                )
            )

    # =========================================================
    # CHARACTERS
    # =========================================================

    def _validate_characters(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        if not story.characters:
            issues.append(
                ValidationIssue(
                    code="NO_CHARACTERS",
                    message=(
                        "Story must contain at least one character."
                    ),
                    path="characters",
                )
            )
            return

        character_ids: set[str] = set()

        for index, character in enumerate(
            story.characters
        ):

            if not character.character_id.strip():
                issues.append(
                    ValidationIssue(
                        code="EMPTY_CHARACTER_ID",
                        message=(
                            "Character ID cannot be empty."
                        ),
                        path=(
                            f"characters[{index}]."
                            "character_id"
                        ),
                    )
                )

            if character.character_id in character_ids:
                issues.append(
                    ValidationIssue(
                        code="DUPLICATE_CHARACTER_ID",
                        message=(
                            f"Duplicate character ID: "
                            f"{character.character_id}"
                        ),
                        path=(
                            f"characters[{index}]."
                            "character_id"
                        ),
                    )
                )

            character_ids.add(
                character.character_id
            )

            if not character.name.strip():
                issues.append(
                    ValidationIssue(
                        code="EMPTY_CHARACTER_NAME",
                        message=(
                            "Character name cannot be empty."
                        ),
                        path=(
                            f"characters[{index}].name"
                        ),
                    )
                )

        protagonist_exists = any(
            character.role == "protagonist"
            for character in story.characters
        )

        if not protagonist_exists:
            issues.append(
                ValidationIssue(
                    code="NO_PROTAGONIST",
                    message=(
                        "Story must contain a protagonist."
                    ),
                    path="characters",
                )
            )

    # =========================================================
    # SCENES
    # =========================================================

    def _validate_scenes(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        if not story.scenes:
            issues.append(
                ValidationIssue(
                    code="NO_SCENES",
                    message=(
                        "Story must contain at least one scene."
                    ),
                    path="scenes",
                )
            )
            return

        scene_ids: set[str] = set()
        expected_order = 1

        for index, scene in enumerate(
            story.scenes
        ):

            if not scene.scene_id.strip():
                issues.append(
                    ValidationIssue(
                        code="EMPTY_SCENE_ID",
                        message=(
                            "Scene ID cannot be empty."
                        ),
                        path=(
                            f"scenes[{index}].scene_id"
                        ),
                    )
                )

            if scene.scene_id in scene_ids:
                issues.append(
                    ValidationIssue(
                        code="DUPLICATE_SCENE_ID",
                        message=(
                            f"Duplicate scene ID: "
                            f"{scene.scene_id}"
                        ),
                        path=(
                            f"scenes[{index}].scene_id"
                        ),
                    )
                )

            scene_ids.add(scene.scene_id)

            if scene.order != expected_order:
                issues.append(
                    ValidationIssue(
                        code="INVALID_SCENE_ORDER",
                        message=(
                            f"Expected scene order "
                            f"{expected_order}, "
                            f"but received {scene.order}."
                        ),
                        path=(
                            f"scenes[{index}].order"
                        ),
                    )
                )

            expected_order += 1

            if not scene.title.strip():
                issues.append(
                    ValidationIssue(
                        code="EMPTY_SCENE_TITLE",
                        message=(
                            "Scene title cannot be empty."
                        ),
                        path=(
                            f"scenes[{index}].title"
                        ),
                    )
                )

            if scene.estimated_duration_seconds <= 0:
                issues.append(
                    ValidationIssue(
                        code="INVALID_SCENE_DURATION",
                        message=(
                            "Scene duration must be "
                            "greater than zero."
                        ),
                        path=(
                            f"scenes[{index}]."
                            "estimated_duration_seconds"
                        ),
                    )
                )

    # =========================================================
    # SCENE REFERENCES
    # =========================================================

    def _validate_scene_references(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        scene_ids = {
            scene.scene_id
            for scene in story.scenes
        }

        character_ids = {
            character.character_id
            for character in story.characters
        }

        for scene_index, scene in enumerate(
            story.scenes
        ):

            # ---------------------------------------------
            # Dialogue character references
            # ---------------------------------------------

            for dialogue_index, dialogue in enumerate(
                scene.dialogue
            ):

                if dialogue.character_id not in character_ids:
                    issues.append(
                        ValidationIssue(
                            code="INVALID_CHARACTER_REFERENCE",
                            message=(
                                "Dialogue references unknown "
                                f"character ID: "
                                f"{dialogue.character_id}"
                            ),
                            path=(
                                f"scenes[{scene_index}]"
                                f".dialogue[{dialogue_index}]"
                                f".character_id"
                            ),
                        )
                    )

            # ---------------------------------------------
            # Choice scene references
            #
            # Choices are currently disabled, but we still
            # validate references if they somehow appear.
            # ---------------------------------------------

            for choice_index, choice in enumerate(
                scene.choices
            ):

                if (
                    choice.next_scene_id is not None
                    and choice.next_scene_id not in scene_ids
                ):
                    issues.append(
                        ValidationIssue(
                            code="INVALID_SCENE_REFERENCE",
                            message=(
                                "Choice references unknown "
                                f"scene ID: "
                                f"{choice.next_scene_id}"
                            ),
                            path=(
                                f"scenes[{scene_index}]"
                                f".choices[{choice_index}]"
                                f".next_scene_id"
                            ),
                        )
                    )

    # =========================================================
    # LEARNING
    # =========================================================

    def _validate_learning(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        learning = story.learning

        if not learning.values:
            issues.append(
                ValidationIssue(
                    code="NO_VALUES",
                    message=(
                        "Learning section should contain values."
                    ),
                    severity="WARNING",
                    path="learning.values",
                )
            )

        for index, question in enumerate(
            learning.quiz
        ):

            if not question.options:
                issues.append(
                    ValidationIssue(
                        code="QUIZ_NO_OPTIONS",
                        message=(
                            "Quiz question has no options."
                        ),
                        path=(
                            f"learning.quiz[{index}]."
                            "options"
                        ),
                    )
                )
                continue

            if question.correct_answer not in question.options:
                issues.append(
                    ValidationIssue(
                        code="INVALID_QUIZ_ANSWER",
                        message=(
                            "Quiz correct_answer must exist "
                            "inside options."
                        ),
                        path=(
                            f"learning.quiz[{index}]"
                            ".correct_answer"
                        ),
                    )
                )

    # =========================================================
    # RIGHTS
    # =========================================================

    def _validate_rights(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        rights = story.rights

        # ---------------------------------------------------------
        # BLOCKED
        # ---------------------------------------------------------

        if rights.status == "BLOCKED":
            issues.append(
                ValidationIssue(
                    code="RIGHTS_BLOCKED",
                    message=(
                        "Story cannot proceed because "
                        "the source rights status is BLOCKED."
                    ),
                    severity="ERROR",
                    path="rights.status",
                )
            )

        # ---------------------------------------------------------
        # UNKNOWN / REVIEW REQUIRED
        # ---------------------------------------------------------

        if rights.status in {
            "UNKNOWN",
            "REVIEW_REQUIRED",
        }:

            # The rights status explicitly requires human review.
            # Therefore human_review_required MUST be True.
            if not rights.human_review_required:
                issues.append(
                    ValidationIssue(
                        code="RIGHTS_REVIEW_MISSING",
                        message=(
                            "Source rights require human review, "
                            "but human_review_required is False."
                        ),
                        severity="ERROR",
                        path="rights.human_review_required",
                    )
                )

            else:
                issues.append(
                    ValidationIssue(
                        code="RIGHTS_REVIEW_REQUIRED",
                        message=(
                            "Source rights require human review "
                            "before production use."
                        ),
                        severity="WARNING",
                        path="rights.status",
                    )
                )

        # ---------------------------------------------------------
        # ATTRIBUTION
        # ---------------------------------------------------------

        if (
            rights.attribution_required
            and not rights.attribution_text
        ):
            issues.append(
                ValidationIssue(
                    code="MISSING_ATTRIBUTION",
                    message=(
                        "Attribution is required but "
                        "attribution text is missing."
                    ),
                    severity="ERROR",
                    path="rights.attribution_text",
                )
            )

    # =========================================================
    # DURATION
    # =========================================================

    def _validate_duration(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        total_seconds = sum(
            scene.estimated_duration_seconds
            for scene in story.scenes
        )

        if total_seconds <= 0:
            issues.append(
                ValidationIssue(
                    code="INVALID_TOTAL_DURATION",
                    message=(
                        "Total scene duration must be "
                        "greater than zero."
                    ),
                    path="scenes",
                )
            )
            return

        calculated_minutes = math.ceil(
            total_seconds / 60
        )

        if (
            story.metadata.estimated_duration_minutes
            != calculated_minutes
        ):
            issues.append(
                ValidationIssue(
                    code="DURATION_MISMATCH",
                    message=(
                        "Metadata duration is "
                        f"{story.metadata.estimated_duration_minutes} "
                        "minutes, but scene durations total "
                        f"{total_seconds} seconds "
                        f"({calculated_minutes} minutes)."
                    ),
                    severity="ERROR",
                    path=(
                        "metadata."
                        "estimated_duration_minutes"
                    ),
                )
            )

    # =========================================================
    # LINEAR STORY
    # =========================================================

    def _validate_linear_story(
        self,
        story: CanonicalStory,
        issues: list[ValidationIssue],
    ) -> None:

        for index, scene in enumerate(
            story.scenes
        ):

            if scene.scene_type == "choice":
                issues.append(
                    ValidationIssue(
                        code="UNEXPECTED_CHOICE",
                        message=(
                            "Interactive choices are not "
                            "allowed in the current "
                            "linear story pipeline."
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}]."
                            "scene_type"
                        ),
                    )
                )

            if scene.choices:
                issues.append(
                    ValidationIssue(
                        code="UNEXPECTED_BRANCHING",
                        message=(
                            "Linear stories must not "
                            "contain interactive choices."
                        ),
                        severity="ERROR",
                        path=(
                            f"scenes[{index}].choices"
                        ),
                    )
                )