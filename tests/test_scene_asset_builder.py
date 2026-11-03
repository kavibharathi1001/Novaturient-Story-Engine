from app.services.scene_asset_builder import (
    SceneAssetBuilder,
)


def test_scene_asset_builder_exists():
    builder = SceneAssetBuilder()

    assert builder is not None
    assert callable(builder.build)


def test_scene_asset_builder_requires_production():
    builder = SceneAssetBuilder()

    try:
        builder.build(
            production=None,
            prompts=[],
        )
        assert False, "Expected ValueError"
    except ValueError as exc:
        assert "ProductionStory is required" in str(exc)


def test_scene_asset_builder_requires_prompts():
    builder = SceneAssetBuilder()

    try:
        builder.build(
            production=None,
            prompts=None,
        )
        assert False, "Expected ValueError"
    except ValueError as exc:
        assert "ProductionStory is required" in str(exc)
