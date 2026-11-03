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
