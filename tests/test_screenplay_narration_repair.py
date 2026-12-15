from types import SimpleNamespace

import pytest

from app.agents.screenplay_agent import ScreenplayAgent
from app.schemas.production_story import ProductionScene, ProductionStory


def make_scene(scene_id: str, order: int) -> ProductionScene:
    return ProductionScene(
        scene_id=scene_id,
        order=order,
        duration_seconds=30,
        title=f"Scene {order}",
        purpose="Introduce the story event.",
        narration="முத்து மகிழ்ச்சியாக நடந்தான்.",
        dialogue=[],
        characters=["C1"],
        location="Tamil village",
        character_actions=["Muthu walks"],
        character_expressions=["happy"],
        camera_direction="medium shot",
        visual_description="A peaceful Tamil village.",
        transition="cut",
        music_mood="gentle",
        sound_effects=[],
    )


def make_production() -> ProductionStory:
    return ProductionStory(
        production_id="production_repair_test",
        title="Test Story",
        tamil_title="சோதனைக் கதை",
        target_duration_minutes=8,
        language="ta",
        characters=["C1"],
        scenes=[make_scene("S1", 1), make_scene("S2", 2)],
        global_visual_style="2D cartoon",
        narration_style="Natural Tamil narration",
        music_style="Gentle music",
    )


def make_story():
    return SimpleNamespace(
        metadata=SimpleNamespace(
            title="Test Story",
            tamil_title="சோதனைக் கதை",
        ),
        characters=[],
        scenes=[],
    )


def test_short_narration_repair_preserves_original_on_failure():
    class FailingLLM:
        def generate_structured(
            self,
            prompt,
            response_model,
            max_completion_tokens=4000,
        ):
            raise RuntimeError("Simulated repair failure")

    agent = ScreenplayAgent(llm_provider=FailingLLM())
    agent._build_production_brief = lambda story: "Compact test story context"
    original = make_production()

    with pytest.raises(RuntimeError, match="Simulated repair failure"):
        agent.regenerate_with_validation_errors(
            story=make_story(),
            previous=original,
            errors=[
                "NARRATION_TOO_SHORT: Scene S1 declares 30s but has only 4 narration words",
                "NARRATION_TOO_SHORT: Scene S2 declares 30s but has only 4 narration words",
            ],
        )

    assert original.scenes[0].narration == "முத்து மகிழ்ச்சியாக நடந்தான்."
    assert original.scenes[1].narration == "முத்து மகிழ்ச்சியாக நடந்தான்."


def test_short_narration_repair_succeeds_in_small_batches():
    class SuccessfulLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(
            self,
            prompt,
            response_model,
            max_completion_tokens=4000,
        ):
            import re

            scene_ids = re.findall(
                r"SCENE_ID:[ \t]*([A-Za-z0-9_-]+)",
                prompt,
            )
            self.calls.append(
                {
                    "scene_ids": scene_ids,
                    "max_completion_tokens": max_completion_tokens,
                }
            )

            assert 1 <= len(scene_ids) <= 3

            # More than the required 45 whitespace-separated words
            # for each 30-second scene.
            narration = (
                "Muthu walked through the village and watched the trees. "
                "Birds sang softly while a gentle breeze moved the leaves. "
                "He greeted his neighbors with kindness and a warm smile. "
                "The villagers welcomed him and shared their happiness. "
                "Muthu continued along the peaceful path feeling hopeful. "
                "He noticed the familiar houses and colorful flowers nearby. "
                "The quiet morning filled his heart with joy and comfort."
            )

            repairs = [
                {"scene_id": scene_id, "narration": narration}
                for scene_id in scene_ids
            ]

            return response_model.model_validate({"repairs": repairs})

    fake_llm = SuccessfulLLM()
    agent = ScreenplayAgent(llm_provider=fake_llm)
    agent._build_production_brief = lambda story: "Compact test story context"

    original = make_production()
    original_narrations = [scene.narration for scene in original.scenes]
    original_ids = [scene.scene_id for scene in original.scenes]
    original_orders = [scene.order for scene in original.scenes]

    repaired = agent.regenerate_with_validation_errors(
        story=make_story(),
        previous=original,
        errors=[
            "NARRATION_TOO_SHORT: Scene S1 declares 30s but has only 4 narration words",
            "NARRATION_TOO_SHORT: Scene S2 declares 30s but has only 4 narration words",
        ],
    )

    assert len(fake_llm.calls) == 1
    assert fake_llm.calls[0]["scene_ids"] == ["S1", "S2"]

    assert [scene.scene_id for scene in repaired.scenes] == original_ids
    assert [scene.order for scene in repaired.scenes] == original_orders

    for scene in repaired.scenes:
        assert len(scene.narration.split()) >= 45

    # Repairs must not mutate the original production object.
    assert [scene.narration for scene in original.scenes] == original_narrations
    assert repaired is not original


def test_short_narration_is_rejected_and_retry_feedback_is_specific():
    class RetryLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(
            self,
            prompt,
            response_model,
            max_completion_tokens=4000,
        ):
            import re

            scene_ids = re.findall(
                r"SCENE_ID:[ \\t]*([A-Za-z0-9_-]+)",
                prompt,
            )

            self.calls.append({
                "prompt": prompt,
                "scene_ids": scene_ids,
            })

            assert scene_ids == ["S1"]

            if len(self.calls) == 1:
                narration = "Muthu walked home."
            else:
                narration = (
                    "Muthu walked slowly through the beautiful village. "
                    "He watched the green trees moving gently in the breeze. "
                    "The birds sang sweet songs above the quiet village path. "
                    "He smiled warmly when he saw his familiar neighbours. "
                    "Everyone greeted him with kindness and happiness that morning. "
                    "He continued walking while enjoying the peaceful surroundings. "
                    "The sunlight made the colourful flowers look bright and lovely. "
                    "Muthu felt happy as he remembered the kindness of his friends."
                )

            return response_model.model_validate({
                "repairs": [{
                    "scene_id": "S1",
                    "narration": narration,
                }]
            })

    fake_llm = RetryLLM()
    agent = ScreenplayAgent(llm_provider=fake_llm)
    agent._build_production_brief = lambda story: "Compact test story context"

    original = make_production()
    original_narration = original.scenes[0].narration

    repaired = agent.regenerate_with_validation_errors(
        story=make_story(),
        previous=original,
        errors=[
            "NARRATION_TOO_SHORT: Scene S1 declares 30s but has only 4 narration words",
        ],
    )

    assert len(fake_llm.calls) == 2

    first_prompt = fake_llm.calls[0]["prompt"]
    second_prompt = fake_llm.calls[1]["prompt"]

    assert "MINIMUM_WORDS: 45" in first_prompt
    assert "TARGET_WORDS:" in first_prompt

    assert "S1: 3/45 words" in second_prompt
    assert "STRICT REPAIR REQUIRED" in second_prompt

    repaired_scene = repaired.scenes[0]

    assert len(repaired_scene.narration.split()) >= 45
    assert original.scenes[0].narration == original_narration
    assert repaired is not original


def test_grouped_narration_repair_batches_three_and_falls_back_on_batch_failure():
    long_narration = (
        "Muthu walked slowly through the beautiful Tamil village every morning. "
        "He watched the green trees moving gently in the cool breeze. "
        "The birds sang sweet songs above the quiet village path. "
        "He smiled warmly when he saw his friendly neighbours nearby. "
        "Everyone greeted him with kindness and shared happy stories together. "
        "He continued walking peacefully while enjoying the bright morning sunlight."
    )

    class GroupedWithFallbackLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(
            self,
            prompt,
            response_model,
            max_completion_tokens=4000,
        ):
            import re

            scene_ids = re.findall(
                r"SCENE_ID:[ \t]*([A-Za-z0-9_-]+)",
                prompt,
            )
            self.calls.append(scene_ids)

            # First grouped batch (S1, S2, S3) succeeds in a single call.
            if scene_ids == ["S1", "S2", "S3"]:
                return response_model.model_validate({
                    "repairs": [
                        {"scene_id": sid, "narration": long_narration}
                        for sid in scene_ids
                    ]
                })

            # Second grouped batch (S4, S5) simulates a parsing/validation failure,
            # triggering graceful fallback to batch_size=1 for S4 and S5.
            if scene_ids == ["S4", "S5"]:
                raise ValueError("Simulated grouped batch parse error")

            assert len(scene_ids) == 1
            return response_model.model_validate({
                "repairs": [
                    {"scene_id": scene_ids[0], "narration": long_narration}
                ]
            })

    scenes = [make_scene(f"S{i}", i) for i in range(1, 6)]
    production = ProductionStory(
        production_id="production_grouped_repair",
        title="Test Story",
        tamil_title="சோதனைக் கதை",
        target_duration_minutes=3,
        language="ta",
        characters=["C1"],
        scenes=scenes,
        global_visual_style="2D cartoon",
        narration_style="Natural Tamil narration",
        music_style="Gentle music",
    )

    llm = GroupedWithFallbackLLM()
    agent = ScreenplayAgent(llm_provider=llm)
    errors = [
        f"NARRATION_TOO_SHORT: Scene S{i} declares 30s but has only 4 narration words"
        for i in range(1, 6)
    ]

    repaired = agent.regenerate_with_validation_errors(
        story=make_story(),
        previous=production,
        errors=errors,
    )

    # Calls: [S1,S2,S3] -> [S4,S5] (failed) -> [S4] -> [S5].
    assert llm.calls == [
        ["S1", "S2", "S3"],
        ["S4", "S5"],
        ["S4"],
        ["S5"],
    ]
    assert all(len(scene.narration.split()) >= 45 for scene in repaired.scenes)

