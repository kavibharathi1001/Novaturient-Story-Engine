from pathlib import Path

import pytest

from app.agents.character_bible_agent import CharacterBibleAgent
from app.orchestrator.media_asset_pipeline import MediaAssetPipeline
from app.orchestrator.media_production_pipeline import (
    MediaProductionPipeline,
)
from app.orchestrator.story_video_pipeline import StoryVideoPipeline
from app.orchestrator.video_assembly_pipeline import (
    VideoAssemblyPipeline,
)
from app.schemas.character import Character
from app.schemas.production_story import (
    ProductionScene,
    ProductionStory,
)
from app.schemas.rights import RightsInfo
from app.schemas.scene import Scene
from app.schemas.source import SourceInfo
from app.schemas.story import (
    CanonicalStory,
    LearningInfo,
    StoryMetadata,
)
from app.services.audio_provider_factory import AudioProviderFactory
from app.services.ffmpeg_service import FFmpegService
from app.services.piper_audio_provider import PiperAudioProvider

from png_test_provider import PNGTestProvider


def build_canonical_story() -> CanonicalStory:
    """Create a small Tamil story for media integration testing."""

    character = Character(
        character_id="paati",
        name="Grandmother",
        tamil_name="பாட்டி",
        role="protagonist",
        species="human",
        age_description="elderly",
        personality=["kind", "gentle"],
        appearance="Elderly Tamil grandmother wearing a green saree",
        abilities=[],
        relationships=[],
        voice_notes=None,
    )

    canonical_scenes = [
        Scene(
            scene_id="scene_001",
            order=1,
            scene_type="narration",
            title="அழகான கிராமம்",
            summary="A grandmother lives in a peaceful village.",
            narration="ஒரு அழகான கிராமத்தில் ஒரு பாட்டி வாழ்ந்து வந்தார்.",
            dialogue=[],
            visual_description=(
                "A peaceful Tamil village with trees and small houses."
            ),
            background_description="A green village in the morning.",
            music_mood=None,
            sound_effects=[],
            choices=[],
            estimated_duration_seconds=4,
        ),
        Scene(
            scene_id="scene_002",
            order=2,
            scene_type="ending",
            title="அன்பான பாட்டி",
            summary="The grandmother smiles peacefully.",
            narration="அந்தப் பாட்டி அனைவரிடமும் அன்பாக இருந்தார்.",
            dialogue=[],
            visual_description=(
                "The grandmother smiles in front of her village home."
            ),
            background_description="A peaceful village courtyard.",
            music_mood=None,
            sound_effects=[],
            choices=[],
            estimated_duration_seconds=4,
        ),
    ]

    return CanonicalStory(
        metadata=StoryMetadata(
            story_id="e2e_tamil_story",
            title="A Tamil Village Story",
            tamil_title="ஒரு கிராமத்துக் கதை",
            language="ta",
            age_group="6-8",
            category="original",
            tags=["Tamil", "test"],
            estimated_duration_minutes=1,
        ),
        source=SourceInfo(
            source_id="test-original-story",
            source_type="original",
            url=None,
            title="Integration Test Story",
            author=None,
            publisher=None,
            language="ta",
            fetched_at=None,
            content_hash=None,
        ),
        rights=RightsInfo(
            status="ALLOWED",
            reason="Original story created specifically for testing.",
            license_name=None,
            attribution_required=False,
            attribution_text=None,
            human_review_required=False,
        ),
        characters=[character],
        scenes=canonical_scenes,
        learning=LearningInfo(
            moral=None,
            values=[],
            vocabulary=[],
            quiz=[],
        ),
        content_warnings=[],
        created_by="test",
        schema_version="1.0",
    )


def build_production_story() -> ProductionStory:
    """Create the corresponding production screenplay."""

    return ProductionStory(
        production_id="production_e2e_tamil_story",
        title="A Tamil Village Story",
        tamil_title="ஒரு கிராமத்துக் கதை",
        target_duration_minutes=1,
        language="ta",
        characters=["paati"],
        scenes=[
            ProductionScene(
                scene_id="scene_001",
                order=1,
                duration_seconds=4,
                title="அழகான கிராமம்",
                purpose="Establish the village and introduce the grandmother.",
                narration=(
                    "ஒரு அழகான கிராமத்தில் ஒரு பாட்டி வாழ்ந்து வந்தார்."
                ),
                dialogue=[],
                characters=["paati"],
                location="Tamil village",
                character_actions=["stands peacefully"],
                character_expressions=["gentle"],
                camera_direction="Wide establishing shot",
                visual_description=(
                    "A friendly grandmother in a green saree "
                    "standing in a peaceful Tamil village."
                ),
                transition="fade",
                music_mood=None,
                sound_effects=[],
            ),
            ProductionScene(
                scene_id="scene_002",
                order=2,
                duration_seconds=4,
                title="அன்பான பாட்டி",
                purpose="Show the grandmother smiling peacefully.",
                narration=(
                    "அந்தப் பாட்டி அனைவரிடமும் அன்பாக இருந்தார்."
                ),
                dialogue=[],
                characters=["paati"],
                location="Village courtyard",
                character_actions=["smiles gently"],
                character_expressions=["happy", "peaceful"],
                camera_direction="Medium shot",
                visual_description=(
                    "The same grandmother smiles in front "
                    "of her village home."
                ),
                transition="fade",
                music_mood=None,
                sound_effects=[],
            ),
        ],
        global_visual_style="Child-friendly animated storybook illustration",
        narration_style="Warm, gentle Tamil narration",
        music_style="None",
    )


@pytest.mark.media
def test_tamil_story_produces_playable_mp4(tmp_path):
    """
    Exercise image generation, Piper narration and FFmpeg assembly.

    Uses real PNG files, a local Piper voice and local FFmpeg.
    Does not call an external LLM or paid image-generation API.
    """

    model_path = Path(
        "models/piper/ta_IN-rasa_male-medium.onnx"
    ).resolve()

    if not model_path.is_file():
        pytest.skip(f"Piper model is missing: {model_path}")

    story = build_canonical_story()
    production = build_production_story()

    # Generate real PNG test images.
    image_provider = PNGTestProvider(
        output_dir=tmp_path / "images"
    )

    media_asset_pipeline = MediaAssetPipeline(
        image_provider=image_provider
    )

    media_pipeline = MediaProductionPipeline(
        character_bible_agent=CharacterBibleAgent(),
        media_asset_pipeline=media_asset_pipeline,
    )

    # Generate actual Tamil narration with local Piper.
    audio_provider = PiperAudioProvider(
        model_path=str(model_path),
        output_dir=str(tmp_path / "audio"),
    )

    video_pipeline = VideoAssemblyPipeline(
        output_dir=str(tmp_path / "video")
    )

    pipeline = StoryVideoPipeline(
        media_pipeline=media_pipeline,
        audio_provider=audio_provider,
        video_pipeline=video_pipeline,
    )

    # Execute the complete workflow.
    result = pipeline.process(
        story=story,
        production=production,
    )

    assert result.success, (
        "Story-to-video pipeline failed: "
        + "; ".join(result.errors)
    )

    assert result.audio_manifest is not None
    assert result.video_manifest is not None

    # Check that narration was generated.
    narration_assets = [
        asset
        for asset in result.audio_manifest.assets
        if asset.audio_type == "narration"
    ]

    assert len(narration_assets) == 2

    for asset in narration_assets:
        assert asset.status == "generated"
        assert asset.file_path is not None
        assert Path(asset.file_path).is_file()
        assert Path(asset.file_path).stat().st_size > 44

    # Check the final video.
    video_manifest = result.video_manifest

    assert video_manifest.status == "completed"
    assert video_manifest.final_video_path is not None

    final_video = Path(video_manifest.final_video_path)

    assert final_video.is_file()
    assert final_video.stat().st_size > 0
    assert video_manifest.total_duration_seconds > 0

    # Verify that FFmpeg can decode both video and audio streams.
    ffmpeg = FFmpegService()

    ffmpeg.run(
        [
            "-v",
            "error",
            "-i",
            str(final_video),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ]
    )

    assert ffmpeg.probe_duration(str(final_video)) > 0