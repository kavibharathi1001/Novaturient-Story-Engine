from types import SimpleNamespace

from app.agents.character_bible_agent import CharacterBibleAgent
from app.services.visual_consistency_agent import (
    VisualConsistencyAgent,
)
from app.orchestrator.media_asset_pipeline import (
    MediaAssetPipeline,
)
from app.orchestrator.media_production_pipeline import (
    MediaProductionPipeline,
)
# from app.schemas.character_bible import (
#     CharacterVisualIdentity,
# )
from app.schemas.character import Character
from app.schemas.production_story import (
    ProductionScene,
    ProductionStory,
)
from app.services.asset_manifest_builder import (
    AssetManifestBuilder,
)
from app.services.mock_image_provider import (
    MockImageGenerationProvider,
)
from app.services.scene_asset_builder import (
    SceneAssetBuilder,
)
from app.services.scene_prompt_builder import (
    ScenePromptBuilder,
)


def test_complete_media_pipeline():

    story = SimpleNamespace(
        metadata=SimpleNamespace(
            story_id="story_integration_001",
            title="Test Story",
            tamil_title="சோதனை கதை",
        ),
        characters=[],
    )

    character = Character(
        character_id="C1",
        name="Muthu",
        tamil_name="முத்து",
        role="protagonist",
        species="human",
        age_description="8-year-old boy",
        personality=[
            "curious",
            "cheerful",
        ],
        appearance=(
            "small child with a round expressive face, "
            "short black hair, large brown eyes, "
            "yellow shirt and blue shorts, "
            "small red thread bracelet"
        ),
        abilities=[],
        relationships=[],
        voice_notes="cheerful young Tamil boy",
    )
    story.characters = [character]

    scene = ProductionScene(
        scene_id="S1",
        order=1,
        duration_seconds=30,
        title="Village Morning",
        purpose="Introduce the main character.",
        narration="Muthu wakes up in the village.",
        dialogue=[],
        characters=["C1"],
        location="Tamil village",
        character_actions=[
            "Muthu walks outside his house"
        ],
        character_expressions=[
            "curious and cheerful"
        ],
        camera_direction=(
            "wide establishing shot"
        ),
        visual_description=(
            "A peaceful Tamil village "
            "in the morning."
        ),
        transition="fade",
        music_mood="happy",
        sound_effects=["birds"],
    )

    production = ProductionStory(
        production_id="production_test_001",
        title="Test Story",
        tamil_title="சோதனை கதை",
        target_duration_minutes=1,
        language="ta",
        characters=["C1"],
        scenes=[scene],
        global_visual_style=(
            "high-quality 2D Tamil "
            "children's animation"
        ),
        narration_style="warm children's narration",
        music_style="light playful Tamil music",
    )

    media_pipeline = MediaAssetPipeline(
        image_provider=MockImageGenerationProvider(
            output_dir=(
                "data/temp/integration_assets"
            )
        )
    )

    pipeline = MediaProductionPipeline(
        character_bible_agent=CharacterBibleAgent(),
        visual_consistency_agent=(
            VisualConsistencyAgent()
        ),
        scene_prompt_builder=ScenePromptBuilder(),
        scene_asset_builder=SceneAssetBuilder(),
        media_asset_pipeline=media_pipeline,
        asset_manifest_builder=(
            AssetManifestBuilder()
        ),
    )

    result = pipeline.process(
        story=story,
        production=production,
    )

    assert result.success is True
    assert result.stage == "completed"

    assert result.manifest is not None

    assert result.manifest.story_id == (
        "story_integration_001"
    )

    assert len(
        result.manifest.assets
    ) == 1

    asset = result.manifest.assets[0]

    assert asset.asset_id == "asset_S1"
    assert asset.scene_id == "S1"
    assert asset.status == "completed"
    assert asset.provider == (
        "MockImageGenerationProvider"
    )
    assert asset.file_path is not None
    assert asset.character_ids == ["C1"]
