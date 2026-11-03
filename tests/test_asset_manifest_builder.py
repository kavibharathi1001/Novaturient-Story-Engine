from app.services.asset_manifest_builder import (
    AssetManifestBuilder,
)


def test_asset_manifest_builder_exists():

    builder = AssetManifestBuilder()

    assert builder is not None
    assert callable(builder.build)


def test_asset_manifest_requires_story_id():

    builder = AssetManifestBuilder()

    try:
        builder.build(
            story_id="",
            production=None,
            assets=[],
            generated_assets=[],
            provider_name="mock",
        )

        assert False, "Expected ValueError"

    except ValueError as exc:

        assert "story_id is required" in str(exc)


def test_asset_manifest_requires_production():

    builder = AssetManifestBuilder()

    try:
        builder.build(
            story_id="story_test",
            production=None,
            assets=[],
            generated_assets=[],
            provider_name="mock",
        )

        assert False, "Expected ValueError"

    except ValueError as exc:

        assert "ProductionStory is required" in str(exc)
