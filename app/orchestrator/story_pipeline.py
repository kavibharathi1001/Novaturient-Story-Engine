from dataclasses import dataclass

from app.agents.story_agent import StoryAgent
from app.agents.validation_agent import ValidationAgent
from app.agents.content_quality_agent import ContentQualityAgent
from app.schemas.story import CanonicalStory
from app.services.story_repository import StoryRepository


@dataclass
class PipelineResult:
    success: bool
    story: CanonicalStory | None
    errors: list[str]


class StoryPipeline:

    def __init__(
        self,
        story_agent=None,
        validation_agent=None,
        quality_agent=None,
        repository=None,
    ):
        self.story_agent = (
            story_agent or StoryAgent()
        )

        self.validation_agent = (
            validation_agent or ValidationAgent()
        )

        self.quality_agent = (
            quality_agent or ContentQualityAgent()
        )

        self.repository = (
            repository or StoryRepository()
        )

    def process(
        self,
        story_text: str,
    ) -> PipelineResult:

        # --------------------------------------------------
        # 1. STORY GENERATION
        # --------------------------------------------------

        story = self.story_agent.generate(
            story_text
        )

        # --------------------------------------------------
        # 2. DETERMINISTIC VALIDATION
        # --------------------------------------------------

        validation = self.validation_agent.validate(
            story
        )

        if not validation.valid:

            errors = [
                f"{issue.code}: {issue.message}"
                for issue in validation.errors
            ]

            return PipelineResult(
                success=False,
                story=story,
                errors=errors,
            )

        # --------------------------------------------------
        # 3. SEMANTIC QUALITY REVIEW
        # --------------------------------------------------

        quality = self.quality_agent.evaluate(
            story
        )

        # Deterministic quality gate.
        #
        # The LLM can provide its own approval signal,
        # but the pipeline requires both:
        #
        # - approved == True
        # - score >= 75
        #
        # This prevents inconsistent LLM decisions
        # from directly reaching persistence.
        if not quality.approved or quality.score < 75:

            errors = [
                "CONTENT_QUALITY_FAILED: "
                f"{quality.summary}"
            ]

            for issue in quality.issues:

                errors.append(
                    f"{issue.code}: "
                    f"{issue.message}"
                )

            return PipelineResult(
                success=False,
                story=story,
                errors=errors,
            )

        # --------------------------------------------------
        # 4. PERSIST ONLY AFTER ALL GATES PASS
        # --------------------------------------------------

        self.repository.save(
            story
        )

        return PipelineResult(
            success=True,
            story=story,
            errors=[],
        )