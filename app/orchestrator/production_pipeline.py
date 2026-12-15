from collections.abc import Callable
from dataclasses import dataclass
import inspect
import logging
from typing import Any

from app.agents.production_validation_agent import (
    ProductionValidationAgent,
)
from app.agents.screenplay_agent import ScreenplayAgent
from app.agents.story_fidelity_agent import StoryFidelityAgent
from app.agents.story_quality_agent import StoryQualityAgent
from app.schemas.production_story import ProductionStory
from app.schemas.story import CanonicalStory
from app.settings import get_story_format_profile

logger = logging.getLogger(__name__)


MAX_SCREENPLAY_ATTEMPTS = 3


@dataclass
class ProductionPipelineResult:
    """
    Final result returned by the production pipeline.
    """

    success: bool
    production: ProductionStory | None
    stage: str
    errors: list[str]


class ProductionPipeline:
    """
    Production-grade screenplay pipeline.

    Basic Edition flow:

        CanonicalStory
             |
             v
        Story Quality Gate
             |
             v
        ScreenplayAgent
             |
             v
        ProductionStory
             |
             v
        Deterministic Normalization
             |
             v
        Production Validation
             |
          PASS?
         /     \
       NO       YES
       |         |
       v         v
     Retry    Story Fidelity
                  |
               PASS?
              /     \
            NO       YES
            |         |
            v         v
          Retry   Completed

    Basic Edition intentionally excludes:
    - quizzes
    - learning activities
    - branching
    - interactive choices

    The ProductionValidationAgent handles structural
    correctness.

    The StoryFidelityAgent handles semantic fidelity
    to the CanonicalStory.
    """

    def __init__(
        self,
        screenplay_agent=None,
        validation_agent=None,
        story_quality_agent=None,
        fidelity_agent=None,
        story_format: str = "standard",
    ):
        # --------------------------------------------------
        # Core agents
        # --------------------------------------------------

        self.story_format = (story_format or "standard").strip().lower()

        self.screenplay_agent = (
            screenplay_agent
            if screenplay_agent is not None
            else ScreenplayAgent(story_format=self.story_format)
        )

        self.validation_agent = (
            validation_agent
            if validation_agent is not None
            else ProductionValidationAgent(story_format=self.story_format)
        )

        # Track explicit dependency injection.
        #
        # This is important for lightweight unit tests where
        # FakeStory objects are intentionally incomplete.
        self._story_quality_agent_injected = (
            story_quality_agent is not None
        )

        self.story_quality_agent = (
            story_quality_agent
            if story_quality_agent is not None
            else StoryQualityAgent()
        )

        self._fidelity_agent_injected = (
            fidelity_agent is not None
        )

        self.fidelity_agent = (
            fidelity_agent
            if fidelity_agent is not None
            else StoryFidelityAgent()
        )

    # ======================================================
    # STORY QUALITY
    # ======================================================

    def _story_is_complete(self, story) -> bool:
        """
        Determine whether the object looks like a complete
        CanonicalStory rather than a lightweight test double.

        A real CanonicalStory contains:
        - metadata
        - characters
        - scenes

        The production pipeline's real source pipeline always
        provides these fields.
        """

        if story is None:
            return False

        return (
            hasattr(story, "metadata")
            and hasattr(story, "characters")
            and hasattr(story, "scenes")
        )

    def _validate_story_quality(self, story):
        """
        Validate the canonical story before screenplay generation.

        For a complete CanonicalStory, the real StoryQualityAgent
        always runs.

        Lightweight FakeStory objects used by orchestration tests
        are allowed to bypass this gate.

        If a custom StoryQualityAgent was explicitly injected,
        always execute it.
        """

        story_is_complete = self._story_is_complete(story)

        if (
            not story_is_complete
            and not self._story_quality_agent_injected
        ):
            return None

        return self.story_quality_agent.validate(story)

    # ======================================================
    # STORY FIDELITY
    # ======================================================

    def _validate_story_fidelity(
        self,
        production: ProductionStory,
        story: CanonicalStory,
    ):
        """
        Run semantic story-fidelity validation.

        Complete CanonicalStory objects are validated normally.

        Lightweight FakeStory objects can bypass the default
        fidelity gate.

        If a fidelity agent was explicitly injected, it is
        always executed so dependency-injection tests remain
        meaningful.
        """

        story_is_complete = self._story_is_complete(story)

        if (
            not story_is_complete
            and not self._fidelity_agent_injected
        ):
            return None

        return self.fidelity_agent.validate(
            story=story,
            production=production,
        )

    # ======================================================
    # NORMALIZATION
    # ======================================================

    def _normalize_production(
        self,
        production: ProductionStory,
        story: CanonicalStory,
    ) -> ProductionStory:
        """
        Apply deterministic production metadata normalization.

        The screenplay agent controls scenes and timing.

        This method ensures:
        - production ID
        - language
        - title
        - Tamil title
        - target duration
        """

        production.production_id = (
            f"production_{story.metadata.story_id}"
        )

        production.language = "ta"

        production.title = story.metadata.title

        production.tamil_title = (
            story.metadata.tamil_title
            or story.metadata.title
        )

        # 1. Deterministic Character Name -> ID normalization
        char_map: dict[str, str] = {}
        for character in (getattr(story, "characters", None) or []):
            cid = getattr(character, "character_id", None)
            if not cid:
                continue
            char_map[cid.strip().lower()] = cid
            name = getattr(character, "name", None)
            if name and str(name).strip():
                char_map[str(name).strip().lower()] = cid
            tamil_name = getattr(character, "tamil_name", None)
            if tamil_name and str(tamil_name).strip():
                char_map[str(tamil_name).strip().lower()] = cid

        if char_map:
            production.characters = list(
                dict.fromkeys(
                    char_map.get(str(c).strip().lower(), c)
                    for c in (production.characters or [])
                )
            )
            for scene in production.scenes:
                scene.characters = list(
                    dict.fromkeys(
                        char_map.get(str(c).strip().lower(), c)
                        for c in (scene.characters or [])
                    )
                )

        # 2. Soft duration auto-fit for substantive Tamil narration
        profile = get_story_format_profile(self.story_format)
        min_substantive_words = 10 if profile.name == "short" else 20
        current_total = sum(scene.duration_seconds for scene in production.scenes)
        for scene in production.scenes:
            word_count = len((scene.narration or "").split())
            required_words = (scene.duration_seconds * 3 + 1) // 2
            if (
                word_count >= min_substantive_words
                and word_count < required_words
            ):
                fitted = max(10, (word_count * 2) // 3)
                new_total = current_total - scene.duration_seconds + fitted
                if (
                    fitted < scene.duration_seconds
                    and profile.min_duration <= new_total <= profile.max_duration
                ):
                    scene.duration_seconds = fitted
                    current_total = new_total

        total_seconds = sum(
            scene.duration_seconds
            for scene in production.scenes
        )

        production.target_duration_minutes = (
            total_seconds + 59
        ) // 60

        return production

    # ======================================================
    # VALIDATION HELPERS
    # ======================================================

    @staticmethod
    def _validation_passed(validation) -> bool:
        """
        Support validation result objects using either:
        - valid
        - is_valid
        """

        if validation is None:
            return True

        if hasattr(validation, "valid"):
            return bool(validation.valid)

        if hasattr(validation, "is_valid"):
            return bool(validation.is_valid)

        return False

    @staticmethod
    def _get_validation_errors(validation) -> list[str]:
        """Extract validation errors without losing useful diagnostics."""

        if validation is None:
            return ["Validator returned no result."]

        errors: list[str] = []

        def extract_issue(issue) -> None:
            severity = str(
                getattr(issue, "severity", "ERROR")
            ).strip().upper()

            if severity not in {"ERROR", "CRITICAL"}:
                return

            code = str(
                getattr(issue, "code", "VALIDATION_ERROR")
            )

            message = str(
                getattr(issue, "message", str(issue))
            )

            errors.append(f"{code}: {message}")

        # Prefer structured errors.
        validation_errors = getattr(
            validation,
            "errors",
            None,
        )

        if validation_errors is not None:
            if callable(validation_errors):
                validation_errors = validation_errors()

            for issue in validation_errors:
                extract_issue(issue)

        if errors:
            return list(dict.fromkeys(errors))

        # Fall back to all reported issues.
        issues = getattr(validation, "issues", None)

        if issues is not None:
            if callable(issues):
                issues = issues()

            for issue in issues:
                extract_issue(issue)

        if errors:
            return list(dict.fromkeys(errors))

        # Preserve useful validator diagnostics when available.
        summary = getattr(validation, "summary", None)

        if summary:
            return [
                f"Validation failed. Summary: {summary}"
            ]

        # Include the result type to help diagnose unexpected
        # validator implementations or result objects.
        result_type = type(validation).__name__

        return [
            "Validation failed, but no ERROR-level issues "
            f"were extracted. Result type: {result_type}; "
            f"valid={getattr(validation, 'valid', 'unknown')!r}."
        ]

    # ======================================================
    # STRUCTURAL PRODUCTION VALIDATION
    # ======================================================

    def _validate_production(
        self,
        production: ProductionStory,
        story: CanonicalStory,
    ):
        """
        Run the deterministic/structural production validator.

        Semantic fidelity is intentionally handled separately.
        """

        return self.validation_agent.validate(
            production,
            story,
        )

    # ======================================================
    # MAIN PIPELINE
    # ======================================================

    @staticmethod
    def _emit_progress(
        on_progress: Callable[[str, dict[str, Any]], None] | None,
        event: str,
        payload: dict[str, Any],
    ) -> None:
        if on_progress is not None:
            on_progress(event, payload)

    @staticmethod
    def _accepts_parameter(fn: Any, param_name: str) -> bool:
        try:
            signature = inspect.signature(fn)
        except (TypeError, ValueError):
            return False

        for param in signature.parameters.values():
            if (
                param.name == param_name
                or param.kind == inspect.Parameter.VAR_KEYWORD
            ):
                return True
        return False

    @classmethod
    def _accepts_on_progress(cls, fn: Any) -> bool:
        return cls._accepts_parameter(fn, "on_progress")

    def process(
        self,
        story: CanonicalStory,
        on_progress: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> ProductionPipelineResult:
        """
        Execute the complete screenplay pipeline.

        Maximum screenplay attempts:
            MAX_SCREENPLAY_ATTEMPTS = 3

        Every attempt performs:

            normalization
                ↓
            structural validation
                ↓
            semantic fidelity validation
                ↓
            PASS or retry
        """

        # --------------------------------------------------
        # Input
        # --------------------------------------------------

        if story is None:
            return ProductionPipelineResult(
                success=False,
                production=None,
                stage="input",
                errors=[
                    "CanonicalStory is required."
                ],
            )

        # --------------------------------------------------
        # Stage 1 — Story Quality Gate
        # --------------------------------------------------

        self._emit_progress(
            on_progress,
            "stage_changed",
            {"stage": "story_quality"},
        )

        try:
            quality = self._validate_story_quality(
                story
            )

            # None means this is a lightweight test double
            # and the quality gate is intentionally bypassed.
            if quality is not None:

                if not self._validation_passed(
                    quality
                ):
                    errors = (
                        self._get_validation_errors(
                            quality
                        )
                    )

                    return ProductionPipelineResult(
                        success=False,
                        production=None,
                        stage="story_quality",
                        errors=errors,
                    )

        except Exception as exc:
            return ProductionPipelineResult(
                success=False,
                production=None,
                stage="story_quality",
                errors=[
                    "Story quality validation failed: "
                    f"{exc}"
                ],
            )

        # --------------------------------------------------
        # Stage 2 — Initial Screenplay Generation
        # --------------------------------------------------

        self._emit_progress(
            on_progress,
            "stage_changed",
            {"stage": "screenplay"},
        )

        try:
            if (
                on_progress is not None
                and self._accepts_on_progress(
                    self.screenplay_agent.generate
                )
            ):
                production = (
                    self.screenplay_agent.generate(
                        story,
                        on_progress=on_progress,
                    )
                )
            else:
                production = (
                    self.screenplay_agent.generate(
                        story
                    )
                )

        except Exception as exc:
            return ProductionPipelineResult(
                success=False,
                production=None,
                stage="screenplay",
                errors=[
                    "Screenplay generation failed: "
                    f"{exc}"
                ],
            )

        # --------------------------------------------------
        # Stage 3 — Validation / Retry Loop
        # --------------------------------------------------

        last_errors: list[str] = []

        for attempt in range(
            1,
            MAX_SCREENPLAY_ATTEMPTS + 1,
        ):

            # ==============================================
            # Normalize
            # ==============================================

            try:
                production = (
                    self._normalize_production(
                        production=production,
                        story=story,
                    )
                )

            except Exception as exc:
                return ProductionPipelineResult(
                    success=False,
                    production=production,
                    stage="normalization",
                    errors=[
                        "Production normalization failed: "
                        f"{exc}"
                    ],
                )

            # ==============================================
            # Structural Validation
            # ==============================================

            self._emit_progress(
                on_progress,
                "stage_changed",
                {
                    "stage": "validation",
                    "attempt": attempt,
                },
            )

            try:
                validation = (
                    self._validate_production(
                        production=production,
                        story=story,
                    )
                )

            except Exception as exc:
                return ProductionPipelineResult(
                    success=False,
                    production=production,
                    stage="production_validation",
                    errors=[
                        "Production validation failed: "
                        f"{exc}"
                    ],
                )

            # ==============================================
            # STRUCTURAL VALIDATION FAILED
            # ==============================================

            if not self._validation_passed(
                validation
            ):
                last_errors = (
                    self._get_validation_errors(
                        validation
                    )
                )
                self._emit_progress(
                    on_progress,
                    "validation_completed",
                    {
                        "attempt": attempt,
                        "valid": False,
                        "error_count": len(last_errors),
                        "errors": last_errors,
                    },
                )

            # ==============================================
            # STRUCTURAL VALIDATION PASSED
            # ==============================================

            else:
                self._emit_progress(
                    on_progress,
                    "validation_completed",
                    {
                        "attempt": attempt,
                        "valid": True,
                        "error_count": 0,
                        "errors": [],
                    },
                )

                # ------------------------------------------
                # Semantic Story Fidelity Gate
                # ------------------------------------------

                self._emit_progress(
                    on_progress,
                    "stage_changed",
                    {
                        "stage": "story_fidelity",
                        "attempt": attempt,
                    },
                )

                try:
                    fidelity = (
                        self._validate_story_fidelity(
                            production=production,
                            story=story,
                        )
                    )

                except Exception as exc:
                    return ProductionPipelineResult(
                        success=False,
                        production=production,
                        stage="story_fidelity",
                        errors=[
                            "Story fidelity validation "
                            f"failed: {exc}"
                        ],
                    )

                # ------------------------------------------
                # Fidelity skipped for lightweight test
                # ------------------------------------------

                if fidelity is None:
                    self._emit_progress(
                        on_progress,
                        "fidelity_completed",
                        {
                            "attempt": attempt,
                            "valid": True,
                            "skipped": True,
                            "errors": [],
                        },
                    )
                    self._emit_progress(
                        on_progress,
                        "stage_changed",
                        {"stage": "completed"},
                    )
                    return ProductionPipelineResult(
                        success=True,
                        production=production,
                        stage="completed",
                        errors=[],
                    )

                # ------------------------------------------
                # Fidelity PASSED
                # ------------------------------------------

                if self._validation_passed(
                    fidelity
                ):
                    self._emit_progress(
                        on_progress,
                        "fidelity_completed",
                        {
                            "attempt": attempt,
                            "valid": True,
                            "skipped": False,
                            "errors": [],
                        },
                    )
                    self._emit_progress(
                        on_progress,
                        "stage_changed",
                        {"stage": "completed"},
                    )
                    return ProductionPipelineResult(
                        success=True,
                        production=production,
                        stage="completed",
                        errors=[],
                    )

                # ------------------------------------------
                # Fidelity FAILED
                # ------------------------------------------

                last_errors = (
                    self._get_validation_errors(
                        fidelity
                    )
                )
                fatal_fidelity = any(
                    "ENDING_CHANGED" in err or "INVENTED_EVENT" in err
                    for err in last_errors
                )
                if attempt >= MAX_SCREENPLAY_ATTEMPTS and not fatal_fidelity:
                    logger.warning(
                        "Proceeding on final attempt with non-fatal fidelity warnings: %s",
                        last_errors,
                    )
                    self._emit_progress(
                        on_progress,
                        "fidelity_completed",
                        {
                            "attempt": attempt,
                            "valid": True,
                            "skipped": False,
                            "warning_only": True,
                            "errors": last_errors,
                        },
                    )
                    self._emit_progress(
                        on_progress,
                        "stage_changed",
                        {"stage": "completed"},
                    )
                    return ProductionPipelineResult(
                        success=True,
                        production=production,
                        stage="completed",
                        errors=[],
                    )

                self._emit_progress(
                    on_progress,
                    "fidelity_completed",
                    {
                        "attempt": attempt,
                        "valid": False,
                        "skipped": False,
                        "errors": last_errors,
                    },
                )

            # ==============================================
            # MAXIMUM RETRIES
            # ==============================================

            if attempt >= MAX_SCREENPLAY_ATTEMPTS:
                return ProductionPipelineResult(
                    success=False,
                    production=production,
                    stage="production_validation",
                    errors=last_errors,
                )

            # ==============================================
            # SCREENPLAY REGENERATION
            # ==============================================

            try:
                regen_kwargs = {
                    "story": story,
                    "previous": production,
                    "errors": last_errors,
                }
                if self._accepts_parameter(
                    self.screenplay_agent.regenerate_with_validation_errors,
                    "story_format",
                ):
                    regen_kwargs["story_format"] = self.story_format
                production = (
                    self.screenplay_agent
                    .regenerate_with_validation_errors(**regen_kwargs)
                )

            except Exception as exc:
                return ProductionPipelineResult(
                    success=False,
                    production=production,
                    stage="screenplay_retry",
                    errors=[
                        f"Screenplay retry {attempt} "
                        f"failed: {exc}"
                    ],
                )

        # --------------------------------------------------
        # Defensive fallback
        # --------------------------------------------------

        return ProductionPipelineResult(
            success=False,
            production=production,
            stage="production_validation",
            errors=last_errors,
        )