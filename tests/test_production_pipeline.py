from app.orchestrator.production_pipeline import (
    ProductionPipeline,
)
from app.schemas.production_story import (
    ProductionScene,
    ProductionStory,
)


class FakeScreenplayAgent:

    def generate(self, story):

        scenes = []

        for i in range(1, 21):

            scenes.append(
                ProductionScene(
                    scene_id=f"PS{i}",
                    order=i,
                    duration_seconds=30,
                    title=f"Scene {i}",
                    purpose="Story progression",
                    narration="இது ஒரு சோதனை காட்சி.",
                    dialogue=[],
                    characters=["C1"],
                    location="Test Location",
                    character_actions=[
                        "Character performs an action."
                    ],
                    character_expressions=[
                        "Happy"
                    ],
                    camera_direction="Medium shot",
                    visual_description=(
                        "A child-friendly cartoon scene."
                    ),
                    transition="Cut",
                    music_mood="gentle",
                    sound_effects=[],
                )
            )

        return ProductionStory(
            production_id="temporary",
            title="Test Story",
            tamil_title="சோதனை கதை",
            target_duration_minutes=10,
            language="ta",
            characters=["C1"],
            scenes=scenes,
            global_visual_style=(
                "Colorful 2D children's cartoon"
            ),
            narration_style=(
                "Warm Tamil children's narration"
            ),
            music_style=(
                "Gentle cinematic children's music"
            ),
        )


class FakeValidationAgent:
    def validate(
        self,
        production,
        canonical_story,
    ):
        class Result:
            valid = True
            errors = []
            issues = []

        return Result()


def test_production_pipeline_success():

    from app.schemas.story import CanonicalStory

    story = None

    # We only need an object with metadata.story_id,
    # metadata.title and metadata.tamil_title for
    # this orchestration test.

    class Metadata:
        story_id = "story_test123"
        title = "Test Story"
        tamil_title = "சோதனை கதை"

    class FakeStory:
        metadata = Metadata()

    pipeline = ProductionPipeline(
        screenplay_agent=FakeScreenplayAgent(),
        validation_agent=FakeValidationAgent(),
    )

    result = pipeline.process(
        FakeStory()
    )

    assert result.success is True

    assert result.stage == "completed"

    assert result.production is not None

    assert (
        result.production.production_id
        == "production_story_test123"
    )

    assert (
        result.production.language
        == "ta"
    )

    assert (
        len(result.production.scenes)
        == 20
    )
class InvalidScreenplayAgent:
    def __init__(self):
        self.generate_calls = 0
        self.retry_calls = 0

    def generate(self, story):
        self.generate_calls += 1

        return ProductionStory(
            production_id="temporary",
            title="Invalid Test Story",
            tamil_title="தவறான சோதனை கதை",
            target_duration_minutes=1,
            language="ta",
            characters=["C1"],
            scenes=[
                ProductionScene(
                    scene_id="PS1",
                    order=1,
                    duration_seconds=30,
                    title="Scene 1",
                    purpose="Invalid screenplay",
                    narration="சோதனை காட்சி.",
                    dialogue=[],
                    characters=["C1"],
                    location="Test Location",
                    character_actions=["Walking"],
                    character_expressions=["Happy"],
                    camera_direction="Medium shot",
                    visual_description="Test scene",
                    transition="Cut",
                    music_mood="gentle",
                    sound_effects=[],
                )
            ],
            global_visual_style="2D children's cartoon",
            narration_style="Tamil children's narration",
            music_style="Gentle children's music",
        )

    def regenerate_with_validation_errors(
        self,
        story,
        previous,
        errors,
    ):
        self.retry_calls += 1
        return previous


def test_production_pipeline_blocks_invalid_screenplay():

    class Metadata:
        story_id = "invalid_story"
        title = "Invalid Story"
        tamil_title = "தவறான கதை"

    class FakeStory:
        metadata = Metadata()

        characters = [
            type(
                "Character",
                (),
                {"character_id": "C1"},
            )()
        ]

    screenplay_agent = InvalidScreenplayAgent()

    pipeline = ProductionPipeline(
        screenplay_agent=screenplay_agent,
    )

    result = pipeline.process(FakeStory())

    assert result.success is False
    assert result.stage == "production_validation"
    assert result.production is not None

    assert screenplay_agent.generate_calls == 1
    assert screenplay_agent.retry_calls == 2

    assert any(
        "TOO_FEW_SCENES" in error
        for error in result.errors
    )

class FakeFidelityAgent:

    def __init__(self, valid=False):
        self.valid = valid
        self.calls = 0

    def validate(
        self,
        story,
        production,
    ):
        self.calls += 1

        class Issue:
            code = "INVENTED_EVENT"
            message = (
                "Screenplay contains an event "
                "not supported by the canonical story."
            )
            severity = "ERROR"

        class Result:
            pass

        result = Result()
        result.valid = self.valid
        result.issues = [] if self.valid else [Issue()]
        result.errors = result.issues

        return result


class RetryScreenplayAgent(FakeScreenplayAgent):

    def __init__(self):
        super().__init__()
        self.retry_calls = 0

    def regenerate_with_validation_errors(
        self,
        story,
        previous,
        errors,
    ):
        self.retry_calls += 1

        return self.generate(story)


def test_story_fidelity_failure_triggers_retry():

    screenplay_agent = RetryScreenplayAgent()

    fidelity_agent = FakeFidelityAgent(
        valid=False
    )

    pipeline = ProductionPipeline(
        screenplay_agent=screenplay_agent,
        validation_agent=FakeValidationAgent(),
        fidelity_agent=fidelity_agent,
    )

    class Metadata:
        story_id = "story_fidelity_test"
        title = "Test Story"
        tamil_title = "சோதனை கதை"

    class FakeStory:
        metadata = Metadata()

    result = pipeline.process(
        FakeStory()
    )

    assert result.success is False
    assert result.stage == "production_validation"
    assert fidelity_agent.calls >= 1
