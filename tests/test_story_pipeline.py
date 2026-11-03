from app.orchestrator.story_pipeline import StoryPipeline
from app.agents.validation_agent import (
    ValidationIssue,
    ValidationResult,
)


class FakeStoryAgent:

    def __init__(self, story):
        self.story = story

    def generate(self, story_text):
        return self.story


class FakeValidationAgent:

    def __init__(self, result):
        self.result = result

    def validate(self, story):
        return self.result


class FakeQualityAgent:

    def __init__(
        self,
        approved=True,
        score=90,
        summary="Quality check passed.",
        issues=None,
    ):
        self.approved = approved
        self.score = score
        self.summary = summary
        self.issues = issues or []

    def evaluate(self, story):

        from app.agents.content_quality_agent import (
            QualityResult,
        )

        return QualityResult(
            approved=self.approved,
            score=self.score,
            summary=self.summary,
            issues=self.issues,
        )


class FakeRepository:

    def __init__(self):
        self.saved_story = None

    def save(self, story):
        self.saved_story = story


def test_valid_story_is_saved():

    from tests.test_validation_agent import (
        create_valid_story,
    )

    story = create_valid_story()

    validation_result = ValidationResult(
        valid=True,
        issues=[],
    )

    repository = FakeRepository()

    pipeline = StoryPipeline(
        story_agent=FakeStoryAgent(story),
        validation_agent=FakeValidationAgent(
            validation_result
        ),
        quality_agent=FakeQualityAgent(
            approved=True,
            score=90,
            summary="Quality check passed.",
        ),
        repository=repository,
    )

    result = pipeline.process(
        "ஒரு சிறிய தமிழ் கதை."
    )

    assert result.success is True
    assert result.story is not None
    assert repository.saved_story is story


def test_invalid_story_is_not_saved():

    from tests.test_validation_agent import (
        create_valid_story,
    )

    story = create_valid_story()

    validation_result = ValidationResult(
        valid=False,
        issues=[
            ValidationIssue(
                code="INVALID_SCENE_REFERENCE",
                message="Invalid scene reference.",
            )
        ],
    )

    repository = FakeRepository()

    pipeline = StoryPipeline(
        story_agent=FakeStoryAgent(story),
        validation_agent=FakeValidationAgent(
            validation_result
        ),
        quality_agent=FakeQualityAgent(
            approved=True,
            score=90,
        ),
        repository=repository,
    )

    result = pipeline.process(
        "ஒரு சிறிய தமிழ் கதை."
    )

    assert result.success is False
    assert result.story is story

    assert repository.saved_story is None

    assert any(
        "INVALID_SCENE_REFERENCE" in error
        for error in result.errors
    )


def test_pipeline_rejects_low_quality_story():

    from tests.test_validation_agent import (
        create_valid_story,
    )

    story = create_valid_story()

    validation_result = ValidationResult(
        valid=True,
        issues=[],
    )

    repository = FakeRepository()

    pipeline = StoryPipeline(
        story_agent=FakeStoryAgent(story),
        validation_agent=FakeValidationAgent(
            validation_result
        ),
        quality_agent=FakeQualityAgent(
            approved=False,
            score=55,
            summary="Story requires revision.",
        ),
        repository=repository,
    )

    result = pipeline.process(
        "ஒரு சிறிய தமிழ் கதை."
    )

    assert result.success is False
    assert result.story is story

    assert repository.saved_story is None

    assert any(
        "CONTENT_QUALITY_FAILED" in error
        for error in result.errors
    )
