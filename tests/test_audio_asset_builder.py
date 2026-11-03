from types import SimpleNamespace

from app.services.audio_asset_builder import (
    AudioAssetBuilder,
)


def test_audio_asset_builder_creates_scene_audio_assets():

    production = SimpleNamespace(
        production_id="production_story123",
        scenes=[
            SimpleNamespace(
                scene_id="S01",
                narration="ஒரு நாள் ஒரு சிறுவன் காட்டுக்குச் சென்றான்.",
                dialogue=[
                    "நான் இங்கே என்ன செய்ய வேண்டும்?"
                ],
                music_mood="gentle",
                sound_effects=[
                    "forest birds"
                ],
                duration_seconds=30,
            )
        ],
    )

    builder = AudioAssetBuilder()

    assets = builder.build(production)

    assert len(assets) == 4

    types = {
        asset.audio_type
        for asset in assets
    }

    assert "narration" in types
    assert "dialogue" in types
    assert "music" in types
    assert "sound_effect" in types


def test_audio_asset_builder_skips_empty_text():

    production = SimpleNamespace(
        production_id="production_story123",
        scenes=[
            SimpleNamespace(
                scene_id="S01",
                narration="",
                dialogue=[""],
                music_mood=None,
                sound_effects=[],
                duration_seconds=30,
            )
        ],
    )

    builder = AudioAssetBuilder()

    assets = builder.build(production)

    assert assets == []

