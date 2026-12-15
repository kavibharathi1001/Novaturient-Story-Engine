import re
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agents.production_validation_agent import ProductionValidationAgent
from app.agents.screenplay_agent import ScreenplayAgent
from app.orchestrator.story_video_pipeline import StoryVideoPipeline
from app.schemas.audio_asset import AudioAssetSpec, AudioManifest
from app.schemas.production_story import (
    ActScenesBatch,
    ProductionScene,
    SceneBeatOutline,
    SceneSkeleton,
)
from app.services.scene_asset_builder import SceneAssetBuilder
from app.services.scene_prompt_builder import SceneVisualPrompt
from app.settings import get_story_format_profile
from tests.test_screenplay_planner import build_sample_canonical_story


def _short_tamil_narration(scene_id: str) -> str:
    return (
        f"{scene_id} அழகான தமிழ் கிராமத்தில் காலை வெயில் தோட்டத்தில் மென்மையாகப் பரவியது. "
        "அன்பான பாட்டி தன் செடிகளுக்கு நீர் ஊற்றும்போது தாகத்தால் வாடிய குருவியைக் கண்டார். "
        "கனிவோடு குளிர்ந்த நீரைக் கிண்ணத்தில் ஊற்றி அதன் அருகில் அமைதியாக வைத்தார்."
    )


class ShortPresetMockLLM:
    def __init__(self, fail_first_chunk_with_length: bool = False):
        self.calls = []
        self.fail_first_chunk_with_length = fail_first_chunk_with_length
        self._did_fail_length = False

    def generate_structured(self, prompt, response_model, max_completion_tokens=4000):
        self.calls.append(
            {
                "response_model": response_model,
                "max_completion_tokens": max_completion_tokens,
                "prompt": prompt,
            }
        )

        if response_model is SceneSkeleton:
            assert "EXACTLY 6 meaningful beats (minimum 5, maximum 8)" in prompt
            assert "between 60 and 120 seconds" in prompt
            beats = [
                SceneBeatOutline(
                    scene_id=f"scene_{i:03d}",
                    order=i,
                    duration_seconds=15,
                    title=f"காட்சி {i}",
                    purpose="Short story beat",
                    location="Tamil village garden",
                    characters=["paati"],
                    beat_summary="Paati tends her garden and helps a thirsty bird.",
                    emotional_tone="warm",
                    transition_hint="fade",
                )
                for i in range(1, 7)
            ]
            return SceneSkeleton(
                production_id="temp_short",
                title="Kind Grandmother",
                tamil_title="அன்பான பாட்டி",
                target_duration_minutes=2,
                language="ta",
                characters=["paati"],
                global_visual_style="2D warm Tamil storybook",
                narration_style="Gentle storytelling",
                music_style="Soft flute",
                scenes=beats,
            )

        if response_model is ActScenesBatch:
            scene_ids = re.findall(r"- scene_id:\s*([A-Za-z0-9_-]+)", prompt)
            orders = [int(x) for x in re.findall(r"order:\s*(\d+)", prompt)]
            durations = [
                int(x) for x in re.findall(r"duration_seconds:\s*(\d+)", prompt)
            ]

            if (
                self.fail_first_chunk_with_length
                and not self._did_fail_length
                and len(scene_ids) > 1
            ):
                self._did_fail_length = True
                raise RuntimeError(
                    "Groq returned an incomplete response because it reached the completion-token limit."
                )

            scenes = [
                ProductionScene(
                    scene_id=sid,
                    order=order,
                    duration_seconds=dur,
                    title=f"காட்சி {order}",
                    purpose="Short story beat",
                    narration=_short_tamil_narration(sid),
                    dialogue=[],
                    characters=["paati"],
                    location="Tamil village garden",
                    character_actions=["Paati smiles gently"],
                    character_expressions=["kind"],
                    camera_direction="Medium close up",
                    visual_description="Paati in sunlit garden.",
                    transition="fade",
                    music_mood="gentle",
                    sound_effects=[],
                )
                for sid, order, dur in zip(scene_ids, orders, durations)
            ]
            return ActScenesBatch(scenes=scenes)

        raise AssertionError(f"Unexpected response_model: {response_model}")


def test_story_format_profiles_keep_standard_default_and_define_short():
    standard = get_story_format_profile("standard")
    assert standard.min_scenes == 16
    assert standard.max_scenes == 20
    assert standard.min_duration == 420
    assert standard.max_duration == 540
    assert (standard.width, standard.height, standard.aspect_ratio) == (1920, 1080, "16:9")

    short_vertical = get_story_format_profile("short", short_aspect_ratio="9:16")
    assert short_vertical.min_scenes == 5
    assert short_vertical.max_scenes == 8
    assert short_vertical.target_scenes == 6
    assert short_vertical.min_duration == 60
    assert short_vertical.max_duration == 120
    assert short_vertical.target_duration == 90
    assert (short_vertical.width, short_vertical.height, short_vertical.aspect_ratio) == (
        1080,
        1920,
        "9:16",
    )

    short_landscape = get_story_format_profile("short", short_aspect_ratio="16:9")
    assert (short_landscape.width, short_landscape.height, short_landscape.aspect_ratio) == (
        1920,
        1080,
        "16:9",
    )


def test_short_screenplay_plans_6_scenes_and_passes_short_validation():
    story = build_sample_canonical_story()
    llm = ShortPresetMockLLM()
    agent = ScreenplayAgent(llm_provider=llm, story_format="short")

    production = agent.generate(story)
    assert len(production.scenes) == 6
    assert 60 <= sum(s.duration_seconds for s in production.scenes) <= 120
    assert production.target_duration_minutes == 2

    # 1 skeleton + 2 chunks of 3 scenes each.
    assert len(llm.calls) == 3

    validation = ProductionValidationAgent(story_format="short").validate(
        production,
        story,
    )
    assert validation.valid is True, validation.errors
    assert validation.errors == []

    # Standard validator still strictly rejects 6 scenes.
    standard_validation = ProductionValidationAgent().validate(production, story)
    assert standard_validation.valid is False
    assert any(e.code == "TOO_FEW_SCENES" for e in standard_validation.errors)


def test_screenplay_agent_bisects_chunk_on_completion_length_error():
    story = build_sample_canonical_story()
    llm = ShortPresetMockLLM(fail_first_chunk_with_length=True)
    agent = ScreenplayAgent(llm_provider=llm, story_format="short")

    production = agent.generate(story)
    assert [s.scene_id for s in production.scenes] == [
        f"scene_{i:03d}" for i in range(1, 7)
    ]
    # 1 planner + 1 failed 3-scene chunk + 2 bisected sub-chunks (1 + 2) + 1 final 3-scene chunk.
    assert len(llm.calls) == 5


def test_scene_asset_builder_uses_short_dimensions():
    story = build_sample_canonical_story()
    production = ScreenplayAgent(
        llm_provider=ShortPresetMockLLM(),
        story_format="short",
    ).generate(story)
    prompts = [
        SceneVisualPrompt(
            scene_id=s.scene_id,
            prompt="Village scene",
            character_ids=["paati"],
        )
        for s in production.scenes
    ]

    vertical_specs = SceneAssetBuilder(
        story_format="short",
        short_aspect_ratio="9:16",
    ).build(production, prompts)
    assert all(
        (spec.width, spec.height, spec.aspect_ratio) == (1080, 1920, "9:16")
        for spec in vertical_specs
    )

    default_specs = SceneAssetBuilder().build(production, prompts)
    assert all(
        (spec.width, spec.height, spec.aspect_ratio) == (1920, 1080, "16:9")
        for spec in default_specs
    )


def test_story_video_pipeline_short_duration_guard(tmp_path):
    import wave

    story = build_sample_canonical_story()
    production = ScreenplayAgent(
        llm_provider=ShortPresetMockLLM(),
        story_format="short",
    ).generate(story)

    image_file = tmp_path / "img.png"
    image_file.write_bytes(b"png")
    audio_file = tmp_path / "audio.wav"
    with wave.open(str(audio_file), "wb") as wav_fp:
        wav_fp.setnchannels(1)
        wav_fp.setsampwidth(2)
        wav_fp.setframerate(8000)
        wav_fp.writeframes(b"\x00\x00" * (8000 * 15))
    final_mp4 = tmp_path / "final.mp4"
    final_mp4.write_bytes(b"mp4")

    image_manifest = SimpleNamespace(
        assets=[
            SimpleNamespace(
                scene_id=s.scene_id,
                status="generated",
                file_path=str(image_file),
            )
            for s in production.scenes
        ]
    )
    media_pipeline = Mock()
    media_pipeline.process.return_value = SimpleNamespace(
        success=True,
        manifest=image_manifest,
        errors=[],
        character_bible=None,
    )

    specs = [
        AudioAssetSpec(
            asset_id=f"{s.scene_id}_narration",
            story_id=story.metadata.story_id,
            production_id=production.production_id,
            scene_id=s.scene_id,
            audio_type="narration",
            text=s.narration,
            language="ta",
            duration_seconds=15.0,
        )
        for s in production.scenes
    ]
    audio_builder = Mock()
    audio_builder.build.return_value = specs

    audio_provider = Mock()
    audio_provider.name = "mock"
    audio_provider.provider_name = "mock"
    audio_provider.model_path = None
    audio_provider.generate.return_value = str(audio_file)

    video_pipeline = Mock()
    video_pipeline.process.return_value = SimpleNamespace(
        status="completed",
        final_video_path=str(final_mp4),
        total_duration_seconds=85.0,
    )

    checkpoint = Mock()
    checkpoint.load_asset.return_value = None
    checkpoint.validate_asset_file.return_value = True

    short_video = StoryVideoPipeline(
        media_pipeline=media_pipeline,
        audio_provider=audio_provider,
        video_pipeline=video_pipeline,
        audio_asset_builder=audio_builder,
        audio_checkpoint_service=checkpoint,
        story_format="short",
    )
    ok = short_video.process(story, production)
    assert ok.success is True

    # Under 85% of 90s should fail cleanly for short preset too.
    video_pipeline.process.return_value = SimpleNamespace(
        status="completed",
        final_video_path=str(final_mp4),
        total_duration_seconds=30.0,
    )
    too_short = short_video.process(story, production)
    assert too_short.success is False
    assert "Final MP4 is too short" in too_short.errors[0]
