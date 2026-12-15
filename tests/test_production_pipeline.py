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


def test_normalize_production_maps_tamil_and_english_character_names_to_ids():
    from app.agents.production_validation_agent import ProductionValidationAgent
    from app.schemas.character import Character
    from app.schemas.production_story import ProductionScene, ProductionStory
    from tests.test_screenplay_planner import build_sample_canonical_story

    story = build_sample_canonical_story()
    story = story.model_copy(
        update={
            "characters": [
                Character(
                    character_id="C1",
                    name="Meera",
                    tamil_name="மீரா",
                    role="protagonist",
                    species="human",
                    age_description="child",
                    personality=["kind"],
                    appearance="Girl in yellow dress",
                    abilities=[],
                    relationships=[],
                    voice_notes=None,
                )
            ]
        }
    )

    narration_18 = " ".join(["அழகான"] * 18)
    scenes = [
        ProductionScene(
            scene_id=f"scene_{i:03d}",
            order=i,
            duration_seconds=12,
            title=f"காட்சி {i}",
            purpose="Beat",
            narration=narration_18,
            dialogue=[],
            characters=["மீரா" if i % 2 == 1 else "Meera"],
            location="Village",
            character_actions=["walks"],
            character_expressions=["happy"],
            camera_direction="medium",
            visual_description="Meera in village",
            transition="fade",
            music_mood="gentle",
            sound_effects=[],
        )
        for i in range(1, 7)
    ]
    prod = ProductionStory(
        production_id="production_norm",
        title="Meera",
        tamil_title="மீரா",
        target_duration_minutes=2,
        language="ta",
        characters=["மீரா", "Meera"],
        scenes=scenes,
        global_visual_style="2D",
        narration_style="Warm",
        music_style="Gentle",
    )

    pipeline = ProductionPipeline(story_format="short")
    normalized = pipeline._normalize_production(prod, story)
    assert normalized.characters == ["C1"]
    assert all(s.characters == ["C1"] for s in normalized.scenes)

    validation = ProductionValidationAgent(story_format="short").validate(
        normalized, story
    )
    assert validation.valid is True, validation.errors


def test_normalize_production_auto_fits_substantive_short_tamil_narration_within_bounds():
    from app.agents.production_validation_agent import ProductionValidationAgent
    from app.schemas.production_story import ProductionScene, ProductionStory
    from tests.test_screenplay_planner import build_sample_canonical_story

    story = build_sample_canonical_story()
    narration_18 = " ".join(["தமிழ்"] * 18)  # >= 10 words -> fits 16s down to 12s
    scenes = [
        ProductionScene(
            scene_id=f"scene_{i:03d}",
            order=i,
            duration_seconds=16,
            title=f"காட்சி {i}",
            purpose="Beat",
            narration=narration_18,
            dialogue=[],
            characters=["paati"],
            location="Village",
            character_actions=["smiles"],
            character_expressions=["warm"],
            camera_direction="medium",
            visual_description="Paati in garden",
            transition="fade",
            music_mood="gentle",
            sound_effects=[],
        )
        for i in range(1, 7)
    ]
    prod = ProductionStory(
        production_id="production_fit",
        title="Kind Grandmother",
        tamil_title="அன்பான பாட்டி",
        target_duration_minutes=2,
        language="ta",
        characters=["paati"],
        scenes=scenes,
        global_visual_style="2D",
        narration_style="Warm",
        music_style="Gentle",
    )

    pipeline = ProductionPipeline(story_format="short")
    normalized = pipeline._normalize_production(prod, story)
    assert all(s.duration_seconds == 12 for s in normalized.scenes)
    assert sum(s.duration_seconds for s in normalized.scenes) == 72

    validation = ProductionValidationAgent(story_format="short").validate(
        normalized, story
    )
    assert validation.valid is True, validation.errors

    # Genuinely stub (< 10 words) scene is NOT auto-fitted and still triggers NARRATION_TOO_SHORT.
    stub_prod = prod.model_copy(
        update={
            "scenes": [
                scenes[0].model_copy(update={"narration": "சிறிய வரி.", "duration_seconds": 16}),
                *scenes[1:],
            ]
        }
    )
    stub_norm = pipeline._normalize_production(stub_prod, story)
    assert stub_norm.scenes[0].duration_seconds == 16
    stub_val = ProductionValidationAgent(story_format="short").validate(
        stub_norm, story
    )
    assert stub_val.valid is False
    assert any(e.code == "NARRATION_TOO_SHORT" for e in stub_val.errors)
