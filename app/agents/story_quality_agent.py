from dataclasses import dataclass, field

from app.schemas.story import CanonicalStory
from app.schemas.production_story import ProductionStory


@dataclass
class StoryQualityIssue:
    code: str
    message: str
    severity: str = "ERROR"
    path: str | None = None


@dataclass
class StoryQualityResult:
    valid: bool
    issues: list[StoryQualityIssue] = field(default_factory=list)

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


class StoryQualityAgent:

    def validate(
        self,
        story: CanonicalStory,
        production: ProductionStory | None = None,
    ) -> StoryQualityResult:

        issues: list[StoryQualityIssue] = []

        self._validate_metadata(story, issues)
        self._validate_characters(story, issues)
        self._validate_scenes(story, issues)
        self._validate_character_references(story, issues)
        self._validate_story_continuity(story, issues)
        self._validate_learning(story, issues)

        if production is not None:
            self._validate_production_fidelity(
                story,
                production,
                issues,
            )

        errors = [
            issue
            for issue in issues
            if issue.severity == "ERROR"
        ]

        return StoryQualityResult(
            valid=len(errors) == 0,
            issues=issues,
        )

    # ---------------------------------------------------------
    # METADATA
    # ---------------------------------------------------------

    def _validate_metadata(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        if not story.metadata.title.strip():
            issues.append(
                StoryQualityIssue(
                    code="EMPTY_TITLE",
                    message="Story title is empty.",
                )
            )

        if story.metadata.language != "ta":
            issues.append(
                StoryQualityIssue(
                    code="INVALID_LANGUAGE",
                    message="Canonical story must be Tamil.",
                )
            )

        if story.metadata.estimated_duration_minutes <= 0:
            issues.append(
                StoryQualityIssue(
                    code="INVALID_DURATION",
                    message="Story duration must be greater than zero.",
                )
            )

    # ---------------------------------------------------------
    # CHARACTERS
    # ---------------------------------------------------------

    def _validate_characters(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        if not story.characters:
            issues.append(
                StoryQualityIssue(
                    code="NO_CHARACTERS",
                    message="Canonical story contains no characters.",
                )
            )
            return

        character_ids = set()

        for character in story.characters:

            if character.character_id in character_ids:
                issues.append(
                    StoryQualityIssue(
                        code="DUPLICATE_CHARACTER_ID",
                        message=(
                            f"Duplicate character ID: "
                            f"{character.character_id}"
                        ),
                    )
                )

            character_ids.add(character.character_id)

            if not character.name.strip():
                issues.append(
                    StoryQualityIssue(
                        code="EMPTY_CHARACTER_NAME",
                        message=(
                            f"Character {character.character_id} "
                            "has no name."
                        ),
                    )
                )

    # ---------------------------------------------------------
    # SCENES
    # ---------------------------------------------------------

    def _validate_scenes(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        if not story.scenes:
            issues.append(
                StoryQualityIssue(
                    code="NO_SCENES",
                    message="Canonical story contains no scenes.",
                )
            )
            return

        orders = [
            scene.order
            for scene in story.scenes
        ]

        expected_orders = list(
            range(1, len(story.scenes) + 1)
        )

        if orders != expected_orders:
            issues.append(
                StoryQualityIssue(
                    code="INVALID_SCENE_ORDER",
                    message=(
                        f"Scene order is {orders}, "
                        f"expected {expected_orders}."
                    ),
                )
            )

        scene_ids = set()

        for scene in story.scenes:

            if scene.scene_id in scene_ids:
                issues.append(
                    StoryQualityIssue(
                        code="DUPLICATE_SCENE_ID",
                        message=(
                            f"Duplicate scene ID: "
                            f"{scene.scene_id}"
                        ),
                    )
                )

            scene_ids.add(scene.scene_id)

            if scene.estimated_duration_seconds <= 0:
                issues.append(
                    StoryQualityIssue(
                        code="INVALID_SCENE_DURATION",
                        message=(
                            f"{scene.scene_id} has invalid duration."
                        ),
                    )
                )

            if scene.choices:
                issues.append(
                    StoryQualityIssue(
                        code="UNEXPECTED_CHOICE",
                        message=(
                            f"{scene.scene_id} contains a choice. "
                            "Current Kadhai Koodu production is linear."
                        ),
                    )
                )

    # ---------------------------------------------------------
    # CHARACTER REFERENCES
    # ---------------------------------------------------------

    def _validate_character_references(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        valid_ids = {
            character.character_id
            for character in story.characters
        }

        for scene in story.scenes:

            for dialogue in scene.dialogue:

                if dialogue.character_id not in valid_ids:
                    issues.append(
                        StoryQualityIssue(
                            code="UNKNOWN_DIALOGUE_CHARACTER",
                            message=(
                                f"{scene.scene_id} references "
                                f"unknown character "
                                f"{dialogue.character_id}."
                            ),
                            path=scene.scene_id,
                        )
                    )

            for choice in scene.choices:

                if choice.next_scene_id:

                    scene_ids = {
                        current.scene_id
                        for current in story.scenes
                    }

                    if choice.next_scene_id not in scene_ids:
                        issues.append(
                            StoryQualityIssue(
                                code="UNKNOWN_NEXT_SCENE",
                                message=(
                                    f"{scene.scene_id} references "
                                    f"unknown next scene "
                                    f"{choice.next_scene_id}."
                                ),
                                path=scene.scene_id,
                            )
                        )

    # ---------------------------------------------------------
    # STORY CONTINUITY
    # ---------------------------------------------------------

    def _validate_story_continuity(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        if len(story.scenes) < 3:
            issues.append(
                StoryQualityIssue(
                    code="TOO_FEW_SCENES",
                    message="Story should contain at least 3 scenes.",
                    severity="WARNING",
                )
            )

        first_scene = story.scenes[0]
        last_scene = story.scenes[-1]

        if not first_scene.narration and not first_scene.summary:
            issues.append(
                StoryQualityIssue(
                    code="WEAK_OPENING",
                    message="Story has no clear opening content.",
                    severity="WARNING",
                )
            )

        if not last_scene.narration and not last_scene.summary:
            issues.append(
                StoryQualityIssue(
                    code="WEAK_ENDING",
                    message="Story has no clear ending content.",
                    severity="WARNING",
                )
            )

    # ---------------------------------------------------------
    # LEARNING
    # ---------------------------------------------------------

    def _validate_learning(
        self,
        story: CanonicalStory,
        issues: list[StoryQualityIssue],
    ):

        if not story.learning.values:
            issues.append(
                StoryQualityIssue(
                    code="NO_VALUES",
                    message="Story contains no learning values.",
                    severity="WARNING",
                )
            )

    # ---------------------------------------------------------
    # PRODUCTION FIDELITY
    # ---------------------------------------------------------

    def _validate_production_fidelity(
        self,
        story: CanonicalStory,
        production: ProductionStory,
        issues: list[StoryQualityIssue],
    ):

        canonical_ids = {
            character.character_id
            for character in story.characters
        }

        for scene in production.scenes:

            for character_id in scene.characters:

                if character_id not in canonical_ids:
                    issues.append(
                        StoryQualityIssue(
                            code="PRODUCTION_UNKNOWN_CHARACTER",
                            message=(
                                f"Production scene "
                                f"{scene.scene_id} references "
                                f"unknown canonical character "
                                f"{character_id}."
                            ),
                            path=scene.scene_id,
                        )
                    )

        canonical_scene_count = len(story.scenes)
        production_scene_count = len(production.scenes)

        if production_scene_count == 0:
            issues.append(
                StoryQualityIssue(
                    code="NO_PRODUCTION_SCENES",
                    message="Production contains no scenes.",
                )
            )

        if production_scene_count < 0.5 * canonical_scene_count:
            issues.append(
                StoryQualityIssue(
                    code="EXCESSIVE_SCENE_REDUCTION",
                    message=(
                        "Production screenplay removed too many "
                        "canonical scenes."
                    ),
                    severity="WARNING",
                )
            )