from app.services.scene_prompt_builder import (
    ScenePromptBuilder,
)


def test_scene_prompt_builder_exists():
    builder = ScenePromptBuilder()

    assert builder is not None
    assert callable(builder.build)


def test_scene_prompt_builder_requires_production():
    builder = ScenePromptBuilder()

    try:
        builder.build(
            production=None,
            character_bible=[],
        )
        assert False, "Expected ValueError"
    except ValueError as exc:
        assert "ProductionStory is required" in str(exc)


def test_scene_prompt_builder_requires_character_bible():
    builder = ScenePromptBuilder()

    try:
        builder.build(
            production=None,
            character_bible=None,
        )
        assert False, "Expected ValueError"
    except ValueError as exc:
        assert "ProductionStory is required" in str(exc)


def test_scene_prompt_builder_produces_five_layer_narrative_to_visual_prompts():
    from app.schemas.character_bible import CharacterVisualIdentity
    from app.schemas.production_story import ProductionScene, ProductionStory
    from app.services.scene_asset_builder import SceneAssetBuilder

    bible = [
        CharacterVisualIdentity(
            character_id="paati",
            canonical_name="Grandmother",
            tamil_name="பாட்டி",
            species="human",
            age_description="elderly",
            body_description="gentle elderly woman",
            face_description="warm round face",
            hair_description="silver hair in a neat bun",
            skin_or_body_color="warm brown",
            eye_description="kind brown eyes",
            clothing_description="green saree with gold border",
            primary_colors=["green", "gold"],
            accessories=["bronze ring"],
            personality_visual_cues=["warm posture"],
            expression_range=["gentle", "joyful"],
            distinctive_features=["neat silver bun"],
            visual_prompt_anchor="paati | Grandmother | green saree with gold border | silver bun",
        )
    ]

    production = ProductionStory(
        production_id="production_test_prompt",
        title="Kind Grandmother",
        tamil_title="அன்பான பாட்டி",
        target_duration_minutes=1,
        language="ta",
        characters=["paati"],
        scenes=[
            ProductionScene(
                scene_id="scene_001",
                order=1,
                duration_seconds=30,
                title="Opening Garden",
                purpose="Introduce grandmother in her garden",
                narration="பாட்டி தோட்டத்தில் செடிகளுக்குத் தண்ணீர் ஊற்றினார்.",
                dialogue=[],
                characters=["paati"],
                location="Tamil village garden",
                character_actions=["waters flowering plants"],
                character_expressions=["peaceful smile"],
                camera_direction="wide establishing shot",
                visual_description="Morning sunlight on green plants.",
                transition="dissolve",
                music_mood="serene",
                sound_effects=["birds chirping"],
            ),
            ProductionScene(
                scene_id="scene_002",
                order=2,
                duration_seconds=30,
                title="Thirsty Bird",
                purpose="Grandmother notices the thirsty bird",
                narration="தாகத்தால் வாடிய பறவையைப் பாட்டி பார்த்தார்.",
                dialogue=[],
                characters=["paati"],
                location="Village courtyard",
                character_actions=["kneels beside water bowl"],
                character_expressions=["compassionate"],
                camera_direction="zoom in close up",
                visual_description="Small bird perched near a clay bowl.",
                transition="fade",
                music_mood="tender",
                sound_effects=[],
            ),
        ],
        global_visual_style="Warm 2D Tamil storybook animation",
        narration_style="Warm Tamil",
        music_style="Gentle flute",
    )

    prompts = ScenePromptBuilder().build(production, bible)
    assert len(prompts) == 2

    p1, p2 = prompts
    for p in prompts:
        assert "1. NARRATIVE CONTEXT" in p.prompt
        assert "2. CHARACTER IDENTITY LOCK" in p.prompt
        assert "3. EMOTIONAL & ACTION CONTEXT" in p.prompt
        assert "4. CINEMATIC VISUAL FRAMING" in p.prompt
        assert "5. NEGATIVE PROMPT HYGIENE" in p.prompt
        assert "paati | Grandmother | green saree with gold border | silver bun" in p.prompt
        assert p.negative_prompt

    assert "Opening scene" in p1.prompt
    assert "Continues from scene scene_001" in p2.prompt
    assert "Opening Garden" in p2.prompt

    assets = SceneAssetBuilder().build(production, prompts)
    assert len(assets) == 2
    assert all(asset.negative_prompt for asset in assets)
    assert "split panels" in assets[0].negative_prompt
