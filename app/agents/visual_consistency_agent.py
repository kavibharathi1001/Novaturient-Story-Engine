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
    Production-grade visual consistency validator.

    The Character Bible is the canonical source of visual identity.

    Responsibilities:
    - Validate Character Bible completeness.
    - Validate scene character references.
    - Detect duplicate character IDs.
    - Detect duplicate canonical names.
    - Detect incomplete visual identities.
    - Preserve environment-only scenes.
    - Prevent accidental character invention.
    """

    REQUIRED_STRING_FIELDS = (
        "canonical_name",
        "species",
        "age_description",
        "body_description",
        "face_description",
        "hair_description",
        "skin_or_body_color",
        "eye_description",
        "clothing_description",
        "visual_prompt_anchor",
    )

    REQUIRED_LIST_FIELDS = (
        "primary_colors",
        "accessories",
        "personality_visual_cues",
        "expression_range",
        "distinctive_features",
    )

    def validate(
        self,
        production: ProductionStory,
        character_bible: list[CharacterVisualIdentity],
    ) -> VisualConsistencyResult:

        issues: list[VisualConsistencyIssue] = []

        # --------------------------------------------------
        # Production validation
        # --------------------------------------------------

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

        # --------------------------------------------------
        # Character Bible validation
        # --------------------------------------------------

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

        bible_map: dict[str, CharacterVisualIdentity] = {}
        name_map: dict[str, str] = {}

        # --------------------------------------------------
        # Validate Character Bible entries
        # --------------------------------------------------

        for character in character_bible:

            character_id = character.character_id

            # Duplicate ID
            if character_id in bible_map:

                issues.append(
                    VisualConsistencyIssue(
                        code="DUPLICATE_CHARACTER_ID",
                        message=(
                            f"Character ID '{character_id}' "
                            f"appears more than once in the "
                            f"Character Bible."
                        ),
                        character_id=character_id,
                    )
                )

                continue

            bible_map[character_id] = character

            # Duplicate canonical name
            normalized_name = (
                character.canonical_name.strip().lower()
            )

            if normalized_name in name_map:

                issues.append(
                    VisualConsistencyIssue(
                        code="DUPLICATE_CHARACTER_NAME",
                        message=(
                            f"Character name "
                            f"'{character.canonical_name}' "
                            f"is shared by character IDs "
                            f"'{name_map[normalized_name]}' "
                            f"and '{character_id}'."
                        ),
                        character_id=character_id,
                    )
                )

            else:
                name_map[normalized_name] = character_id

            # --------------------------------------------------
            # Required string fields
            # --------------------------------------------------

            for field_name in self.REQUIRED_STRING_FIELDS:

                value = getattr(character, field_name, None)

                if value is None or not str(value).strip():

                    issues.append(
                        VisualConsistencyIssue(
                            code="INCOMPLETE_CHARACTER_IDENTITY",
                            message=(
                                f"Character '{character_id}' "
                                f"is missing required visual "
                                f"identity field "
                                f"'{field_name}'."
                            ),
                            character_id=character_id,
                        )
                    )

            # --------------------------------------------------
            # Required list fields
            # --------------------------------------------------

            for field_name in self.REQUIRED_LIST_FIELDS:

                value = getattr(character, field_name, None)

                if value is None or not isinstance(value, list):

                    issues.append(
                        VisualConsistencyIssue(
                            code="INVALID_CHARACTER_VISUAL_LIST",
                            message=(
                                f"Character '{character_id}' "
                                f"has invalid visual identity "
                                f"field '{field_name}'."
                            ),
                            character_id=character_id,
                        )
                    )

        # --------------------------------------------------
        # Validate production scene references
        # --------------------------------------------------

        for scene in production.scenes:

            scene_character_ids = list(scene.characters)

            # Detect duplicate character references
            if len(scene_character_ids) != len(
                set(scene_character_ids)
            ):

                issues.append(
                    VisualConsistencyIssue(
                        code="DUPLICATE_SCENE_CHARACTER",
                        message=(
                            f"Scene '{scene.scene_id}' "
                            f"references the same character "
                            f"more than once."
                        ),
                        scene_id=scene.scene_id,
                    )
                )

            # --------------------------------------------------
            # Environment-only scene
            # --------------------------------------------------

            if not scene_character_ids:
                continue

            # --------------------------------------------------
            # Character references
            # --------------------------------------------------

            for character_id in scene_character_ids:

                character = bible_map.get(character_id)

                if character is None:

                    issues.append(
                        VisualConsistencyIssue(
                            code="UNKNOWN_CHARACTER",
                            message=(
                                f"Character '{character_id}' "
                                f"is not present in the "
                                f"Character Bible."
                            ),
                            scene_id=scene.scene_id,
                            character_id=character_id,
                        )
                    )

                    continue

                # --------------------------------------------------
                # Identity anchor validation
                # --------------------------------------------------

                if not character.visual_prompt_anchor.strip():

                    issues.append(
                        VisualConsistencyIssue(
                            code="MISSING_VISUAL_ANCHOR",
                            message=(
                                f"Character '{character_id}' "
                                f"has no visual prompt anchor."
                            ),
                            scene_id=scene.scene_id,
                            character_id=character_id,
                        )
                    )

        # --------------------------------------------------
        # Scene-level sanity checks
        # --------------------------------------------------

        scene_ids: set[str] = set()

        for scene in production.scenes:

            if scene.scene_id in scene_ids:

                issues.append(
                    VisualConsistencyIssue(
                        code="DUPLICATE_SCENE_ID",
                        message=(
                            f"Scene ID '{scene.scene_id}' "
                            f"appears more than once."
                        ),
                        scene_id=scene.scene_id,
                    )
                )

            scene_ids.add(scene.scene_id)

        # --------------------------------------------------
        # Final result
        # --------------------------------------------------

        has_errors = any(
            issue.severity == "ERROR"
            for issue in issues
        )

        return VisualConsistencyResult(
            valid=not has_errors,
            issues=issues,
        )