from dataclasses import dataclass, field

from app.schemas.character_bible import CharacterVisualIdentity
from app.schemas.production_story import ProductionStory


@dataclass
class VisualConsistencyIssue:
    code: str
    message: str
    severity: str = "ERROR"
    scene_id: str | None = None
    character_id: str | None = None


@dataclass
class VisualConsistencyResult:
    valid: bool
    issues: list[VisualConsistencyIssue] = field(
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


class VisualConsistencyAgent:
    """
    Validates production scenes against the Character Bible.

    The Character Bible is the canonical source of visual identity.
    """

    def validate(
        self,
        production: ProductionStory,
        character_bible: list[CharacterVisualIdentity],
    ) -> VisualConsistencyResult:

        issues = []

        if production is None:
            issues.append(
                VisualConsistencyIssue(
                    code="MISSING_PRODUCTION",
                    message="ProductionStory is required.",
                )
            )

            return VisualConsistencyResult(
                valid=False,
                issues=issues,
            )

        if character_bible is None:
            issues.append(
                VisualConsistencyIssue(
                    code="MISSING_CHARACTER_BIBLE",
                    message="Character Bible is required.",
                )
            )

            return VisualConsistencyResult(
                valid=False,
                issues=issues,
            )

        bible_map = {
            character.character_id: character
            for character in character_bible
        }

        for scene in production.scenes:

            for character_id in scene.characters:

                if character_id not in bible_map:

                    issues.append(
                        VisualConsistencyIssue(
                            code="UNKNOWN_CHARACTER",
                            message=(
                                f"Character '{character_id}' "
                                f"is not present in the Character Bible."
                            ),
                            scene_id=scene.scene_id,
                            character_id=character_id,
                        )
                    )

        return VisualConsistencyResult(
            valid=not any(
                issue.severity == "ERROR"
                for issue in issues
            ),
            issues=issues,
        )