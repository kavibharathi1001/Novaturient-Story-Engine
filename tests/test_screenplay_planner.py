import re

from app.agents.production_validation_agent import ProductionValidationAgent
from app.agents.screenplay_agent import ScreenplayAgent
from app.schemas.character import Character
from app.schemas.production_story import (
    ActScenesBatch,
    ProductionScene,
    ProductionStory,
    SceneBeatOutline,
    SceneSkeleton,
)
from app.schemas.rights import RightsInfo
from app.schemas.scene import Scene
from app.schemas.source import SourceInfo
from app.schemas.story import CanonicalStory, LearningInfo, StoryMetadata


def build_sample_canonical_story() -> CanonicalStory:
    return CanonicalStory(
        metadata=StoryMetadata(
            story_id="story_planner_001",
            title="Kind Grandmother",
            tamil_title="அன்பான பாட்டி",
            language="ta",
            age_group="6-8",
            category="folktale",
            tags=["kindness"],
            estimated_duration_minutes=8,
        ),
        source=SourceInfo(
            source_id="src_planner_001",
            source_type="original",
            url=None,
            title="Kind Grandmother",
            author=None,
            publisher=None,
            language="ta",
            fetched_at=None,
            content_hash="abc123",
        ),
        rights=RightsInfo(
            status="ALLOWED",
            reason="Original test story",
            license_name=None,
            attribution_required=False,
            attribution_text=None,
            human_review_required=False,
        ),
        characters=[
            Character(
                character_id="paati",
                name="Grandmother",
                tamil_name="பாட்டி",
                role="protagonist",
                species="human",
                age_description="elderly",
                personality=["kind"],
                appearance="Elderly grandmother in a green saree",
                abilities=[],
                relationships=[],
                voice_notes=None,
            )
        ],
        scenes=[
            Scene(
                scene_id="S1",
                order=1,
                scene_type="narration",
                title="தோட்டத்தில் பாட்டி",
                summary="Grandmother waters her garden.",
                narration="பாட்டி தன் தோட்டத்திற்குத் தண்ணீர் ஊற்றினார்.",
                dialogue=[],
                visual_description="Village garden in morning sun.",
                background_description="Tamil village courtyard",
                music_mood="gentle",
                sound_effects=[],
                choices=[],
                estimated_duration_seconds=30,
            ),
            Scene(
                scene_id="S2",
                order=2,
                scene_type="ending",
                title="பறவைக்கு உதவி",
                summary="Grandmother gives water to a thirsty bird.",
                narration="தாகத்தால் வாடிய பறவைக்குப் பாட்டி தண்ணீர் கொடுத்தார்.",
                dialogue=[],
                visual_description="Bird drinking water happily.",
                background_description="Tamil village garden",
                music_mood="joyful",
                sound_effects=[],
                choices=[],
                estimated_duration_seconds=30,
            ),
        ],
        learning=LearningInfo(
            moral="அன்பும் கருணையும் சிறந்தது.",
            values=["kindness"],
            vocabulary=[],
            quiz=[],
        ),
        content_warnings=[],
        created_by="Kadhai Koodu Story Factory",
        schema_version="1.0.0",
    )


def _long_tamil_narration(scene_id: str) -> str:
    # 54 whitespace-separated words (well above 42+ words for 28s scenes).
    base = (
        f"காட்சி {scene_id} தொடங்கும் போது அழகான தமிழ் கிராமத்தில் காலை சூரியன் ஒளிர்ந்தது. "
        "அன்பான பாட்டி தன் வீட்டின் முன்பிருந்த பசுமையான தோட்டத்தில் செடிகளுக்குத் தண்ணீர் ஊற்றினார். "
        "வண்ணமயமான மலர்கள் மென்மையான காற்றில் அசைந்து கொண்டிருந்தன. "
        "அருகிலுள்ள மரக்கிளையில் ஒரு சிறிய பறவை தாகத்துடன் அமர்ந்திருப்பதைப் பாட்டி அன்போடு கவனித்தார். "
        "அவர் மெதுவாகச் சென்று குளிர்ந்த நீரை ஒரு பாத்திரத்தில் நிரப்பி அதன் அருகே வைத்தார். "
        "அந்தக் காட்சி குழந்தைகளின் மனதில் கருணையையும் மகிழ்ச்சியையும் விதைத்தது."
    )
    return base


class TwoStageRecordingLLM:
    def __init__(self):
        self.calls = []

    def generate_structured(
        self,
        prompt,
        response_model,
        max_completion_tokens=4000,
    ):
        self.calls.append(
            {
                "response_model": response_model,
                "prompt": prompt,
                "max_completion_tokens": max_completion_tokens,
            }
        )

        if response_model is SceneSkeleton:
            beats = [
                SceneBeatOutline(
                    scene_id=f"scene_{i:03d}",
                    order=i,
                    duration_seconds=28,
                    title=f"காட்சி {i}",
                    purpose="Advance canonical story beat",
                    location="Tamil village garden",
                    characters=["paati", "invented_char"],
                    beat_summary=f"Beat {i} summary",
                    emotional_tone=f"warm_tone_{i}",
                    transition_hint=f"dissolve_{i}",
                )
                for i in range(1, 19)
            ]
            return SceneSkeleton(
                production_id="temporary",
                title="Kind Grandmother",
                tamil_title="அன்பான பாட்டி",
                target_duration_minutes=9,
                language="ta",
                characters=["paati"],
                global_visual_style="Warm 2D Tamil storybook animation",
                narration_style="Gentle expressive Tamil narration",
                music_style="Soft acoustic flute and strings",
                scenes=beats,
            )

        if response_model is ActScenesBatch:
            scene_ids = re.findall(r"- scene_id:\s*([A-Za-z0-9_-]+)", prompt)
            orders = [int(x) for x in re.findall(r"order:\s*(\d+)", prompt)]
            durations = [
                int(x) for x in re.findall(r"duration_seconds:\s*(\d+)", prompt)
            ]

            scenes = []
            for scene_id, order, duration in zip(scene_ids, orders, durations):
                scenes.append(
                    ProductionScene(
                        scene_id=scene_id,
                        order=order,
                        duration_seconds=duration,
                        title=f"காட்சி {order}",
                        purpose="Canonical story beat",
                        narration=_long_tamil_narration(scene_id)
                        + f" FINAL_MARKER_{scene_id}.",
                        dialogue=[],
                        characters=["paati"],
                        location="Tamil village garden",
                        character_actions=["Paati waters the plants"],
                        character_expressions=["gentle smile"],
                        camera_direction="Medium shot",
                        visual_description="Paati standing in the sunlit garden.",
                        transition=f"fade_{order}",
                        music_mood="gentle",
                        sound_effects=[],
                    )
                )

            return ActScenesBatch(scenes=scenes)

        raise AssertionError(f"Unexpected response_model: {response_model}")


def test_two_stage_planner_and_chunked_workers_pass_validation():
    story = build_sample_canonical_story()
    llm = TwoStageRecordingLLM()
    agent = ScreenplayAgent(llm_provider=llm)

    events = []
    production = agent.generate(
        story,
        on_progress=lambda event, payload: events.append((event, payload)),
    )

    assert isinstance(production, ProductionStory)
    assert production.production_id == "production_story_planner_001"
    assert len(production.scenes) == 18

    # 1 SceneSkeleton planner call + 6 ActScenesBatch calls (3 scenes each for 18 scenes).
    assert len(llm.calls) == 7
    assert llm.calls[0]["response_model"] is SceneSkeleton
    assert llm.calls[0]["max_completion_tokens"] == 2200
    assert all(
        call["response_model"] is ActScenesBatch for call in llm.calls[1:]
    )
    assert all(call["max_completion_tokens"] == 2600 for call in llm.calls[1:])

    # Canonical character filtering stripped "invented_char".
    assert all(scene.characters == ["paati"] for scene in production.scenes)

    # First chunk has no previous continuity tail; subsequent chunks include
    # the previous chunk's final scene continuity marker, tone, and transition.
    assert "None (this is the opening act)." in llm.calls[1]["prompt"]
    assert "FINAL_MARKER_scene_003." in llm.calls[2]["prompt"]
    assert "warm_tone_3" in llm.calls[2]["prompt"]
    assert "fade_3" in llm.calls[2]["prompt"]

    assert "FINAL_MARKER_scene_006." in llm.calls[3]["prompt"]
    assert "FINAL_MARKER_scene_009." in llm.calls[4]["prompt"]
    assert "FINAL_MARKER_scene_012." in llm.calls[5]["prompt"]
    assert "FINAL_MARKER_scene_015." in llm.calls[6]["prompt"]

    # Chunk prompts include explicit minimum and target narration word counts.
    assert "minimum_narration_words: 42" in llm.calls[1]["prompt"]
    assert "target_narration_words: 48" in llm.calls[1]["prompt"]

    # Progress callback events emitted in exact order.
    assert [event for event, _ in events] == [
        "skeleton_planned",
        "act_chunk_expanded",
        "act_chunk_expanded",
        "act_chunk_expanded",
        "act_chunk_expanded",
        "act_chunk_expanded",
        "act_chunk_expanded",
    ]
    assert events[0][1]["scene_count"] == 18
    assert [payload["scene_count"] for _, payload in events[1:]] == [3, 3, 3, 3, 3, 3]

    # Assembled ProductionStory passes deterministic ProductionValidationAgent.
    validation = ProductionValidationAgent().validate(production, story)
    assert validation.valid is True, validation.errors
    assert validation.errors == []


def test_skeleton_rebalances_out_of_range_durations_and_supports_legacy_single_shot():
    story = build_sample_canonical_story()

    class ShortSkeletonLLM(TwoStageRecordingLLM):
        def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
            if response_model is SceneSkeleton:
                beats = [
                    SceneBeatOutline(
                        scene_id=f"scene_{i:03d}",
                        order=i,
                        duration_seconds=15,  # 18 * 15 = 270s (< 420s)
                        title=f"காட்சி {i}",
                        purpose="Story beat",
                        location="Village",
                        characters=["paati"],
                        beat_summary="Beat summary",
                        emotional_tone="calm",
                        transition_hint="fade",
                    )
                    for i in range(1, 19)
                ]
                return SceneSkeleton(
                    production_id="temp",
                    title="Kind Grandmother",
                    tamil_title="அன்பான பாட்டி",
                    target_duration_minutes=5,
                    language="ta",
                    characters=["paati"],
                    global_visual_style="2D animation",
                    narration_style="Warm narration",
                    music_style="Gentle music",
                    scenes=beats,
                )
            return super().generate_structured(prompt, response_model, max_completion_tokens)

    agent = ScreenplayAgent(llm_provider=ShortSkeletonLLM())
    production = agent.generate(story)
    total_seconds = sum(scene.duration_seconds for scene in production.scenes)
    assert 420 <= total_seconds <= 540

    class SingleShotLLM:
        def __init__(self):
            self.models = []

        def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
            self.models.append(response_model)
            return ProductionStory(
                production_id="production_story_planner_001",
                title="Kind Grandmother",
                tamil_title="அன்பான பாட்டி",
                target_duration_minutes=8,
                language="ta",
                characters=["paati"],
                scenes=[],
                global_visual_style="2D",
                narration_style="Warm",
                music_style="Soft",
            )

    legacy_llm = SingleShotLLM()
    legacy_agent = ScreenplayAgent(llm_provider=legacy_llm, chunked=False)
    legacy_prod = legacy_agent.generate(story)
    assert legacy_llm.models == [ProductionStory]
    assert legacy_prod.production_id == "production_story_planner_001"


def test_regenerate_full_with_validation_errors_respects_short_story_format():
    story = build_sample_canonical_story()
    captured = {}

    class RegenRecordingLLM:
        def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
            captured["prompt"] = prompt
            captured["response_model"] = response_model
            return ProductionStory(
                production_id="production_story_planner_001",
                title="Kind Grandmother",
                tamil_title="அன்பான பாட்டி",
                target_duration_minutes=2,
                language="ta",
                characters=["paati"],
                scenes=[],
                global_visual_style="2D",
                narration_style="Warm",
                music_style="Soft",
            )

    previous = ProductionStory(
        production_id="production_story_planner_001",
        title="Kind Grandmother",
        tamil_title="அன்பான பாட்டி",
        target_duration_minutes=2,
        language="ta",
        characters=["paati"],
        scenes=[],
        global_visual_style="2D",
        narration_style="Warm",
        music_style="Soft",
    )

    agent = ScreenplayAgent(llm_provider=RegenRecordingLLM())
    agent._regenerate_full_with_validation_errors(
        story=story,
        previous=previous,
        errors=["FIDELITY_ERROR: Ending drifted."],
        story_format="short",
    )

    prompt = captured["prompt"]
    assert captured["response_model"] is ProductionStory
    assert "5-8 scenes" in prompt
    assert "60-120" in prompt
    assert "at least 23 Tamil words for a 15s scene" in prompt
    assert "(duration_seconds * 3 + 1) // 2" in prompt
    assert "16-20 scenes" not in prompt
    assert "420-540" not in prompt
    assert "18 scenes" not in prompt
    assert "480 seconds" not in prompt
