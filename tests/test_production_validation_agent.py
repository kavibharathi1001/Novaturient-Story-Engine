from types import SimpleNamespace

from app.agents.production_validation_agent import (
    ProductionValidationAgent,
)
from app.schemas.character import Character
from app.schemas.production_story import (
    ProductionScene,
    ProductionStory,
)


def create_canonical_story():
    return SimpleNamespace(
        characters=[
            Character(
                character_id="C1",
                name="Muthu",
                tamil_name="முத்து",
                role="protagonist",
                species="human",
                age_description="8-year-old boy",
                personality=["curious", "cheerful"],
                appearance=(
                    "small child with a round expressive face, "
                    "short black hair, large brown eyes, "
                    "yellow shirt and blue shorts"
                ),
                abilities=[],
                relationships=[],
                voice_notes="cheerful Tamil boy",
            )
        ]
    )


def create_scene(
    scene_id="S1",
    order=1,
    duration_seconds=30,
    narration=(
    "முத்து ஒரு அழகான தமிழ் கிராமத்தில் வாழ்ந்து வந்தான். "
    "ஒவ்வொரு காலையிலும் அவன் மகிழ்ச்சியுடன் வீட்டை விட்டு வெளியே செல்வான். "
    "கிராமத்தின் அழகையும் பறவைகளின் இனிய குரலையும் ரசித்தபடி "
    "அவன் தனது நண்பர்களைச் சந்திக்க நடந்து சென்றான். "
    "வழியில் இருந்த மரங்களையும் வீடுகளையும் கவனித்தான். "
    "அன்று அவனுக்கு ஒரு புதிய அனுபவம் கிடைக்கப் போகிறது."
    ),
    characters=None,
):
    return ProductionScene(
        scene_id=scene_id,
        order=order,
        duration_seconds=duration_seconds,
        title="Village Morning",
        purpose="Introduce the character.",
        narration=(
        "Muthu lived in a beautiful Tamil village. Every morning, "
        "he happily walked outside his home and enjoyed the peaceful "
        "surroundings. He listened to birds singing in the trees and "
        "watched the villagers beginning their daily work. As he walked "
        "along the village path, he noticed houses, plants, and trees. "
        "He greeted the people he met and continued with a cheerful smile. "
        "It was a pleasant morning, and a new experience was waiting for him."
    ),
        dialogue=[],
        characters=characters if characters is not None else ["C1"],
        location="Tamil village",
        character_actions=["Muthu walks outside"],
        character_expressions=["happy"],
        camera_direction="wide establishing shot",
        visual_description="A peaceful Tamil village.",
        transition="fade",
        music_mood="happy",
        sound_effects=["birds"],
    )


def create_valid_production():
    scenes = [
        create_scene(
            scene_id=f"S{i}",
            order=i,
            duration_seconds=30,
        )
        for i in range(1, 17)
    ]

    return ProductionStory(
        production_id="production_test_001",
        title="Test Story",
        tamil_title="சோதனை கதை",
        target_duration_minutes=8,
        language="ta",
        characters=["C1"],
        scenes=scenes,
        global_visual_style="2D Tamil children's animation",
        narration_style="warm children's narration",
        music_style="light playful Tamil music",
    )


def test_valid_production_passes():
    production = create_valid_production()
    story = create_canonical_story()

    result = ProductionValidationAgent().validate(
        production,
        story,
    )

    assert result.valid is True
    assert result.errors == []


def test_non_tamil_production_is_rejected():
    production = create_valid_production()
    production.language = "en"

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "INVALID_LANGUAGE"
        for issue in result.errors
    )


def test_too_few_scenes_are_rejected():
    production = create_valid_production()
    production.scenes = production.scenes[:15]

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "TOO_FEW_SCENES"
        for issue in result.errors
    )


def test_invalid_scene_order_is_detected():
    production = create_valid_production()
    production.scenes[1].order = 99

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "INVALID_SCENE_ORDER"
        for issue in result.errors
    )


def test_empty_narration_is_detected():
    production = create_valid_production()
    production.scenes[0].narration = ""

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "EMPTY_NARRATION"
        for issue in result.errors
    )


def test_duration_too_short_is_detected():
    production = create_valid_production()

    for scene in production.scenes:
        scene.duration_seconds = 20

    production.target_duration_minutes = 6

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "TOTAL_DURATION_TOO_SHORT"
        for issue in result.errors
    )


def test_target_duration_mismatch_is_detected():
    production = create_valid_production()
    production.target_duration_minutes = 7

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "TARGET_DURATION_MISMATCH"
        for issue in result.errors
    )


def test_unknown_character_is_detected():
    production = create_valid_production()
    production.scenes[0].characters = ["UNKNOWN"]

    result = ProductionValidationAgent().validate(
        production,
        create_canonical_story(),
    )

    assert result.valid is False
    assert any(
        issue.code == "UNKNOWN_CHARACTER"
        for issue in result.errors
    )
