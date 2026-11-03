from app.schemas.audio_asset import AudioAssetSpec
from app.schemas.production_story import ProductionStory


class AudioAssetBuilder:
    """
    Converts ProductionStory into deterministic audio specifications.

    No LLM call is made here.

    Basic Edition supports:
    - narration
    - dialogue
    - music
    - sound effects
    """

    def build(
        self,
        production: ProductionStory,
    ) -> list[AudioAssetSpec]:

        if production is None:
            raise ValueError(
                "ProductionStory is required."
            )

        assets: list[AudioAssetSpec] = []

        for scene in production.scenes:

            # ----------------------------------------------
            # Narration
            # ----------------------------------------------

            if scene.narration.strip():

                assets.append(
                    AudioAssetSpec(
                        asset_id=(
                            f"{scene.scene_id}_narration"
                        ),
                        story_id=(
                            production.production_id
                            .replace(
                                "production_",
                                "",
                                1,
                            )
                        ),
                        production_id=(
                            production.production_id
                        ),
                        scene_id=scene.scene_id,
                        audio_type="narration",
                        text=scene.narration,
                        language="ta",
                        duration_seconds=(
                            scene.duration_seconds
                        ),
                        priority=1,
                    )
                )

            # ----------------------------------------------
            # Dialogue
            # ----------------------------------------------

            for index, dialogue in enumerate(
                scene.dialogue,
                start=1,
            ):

                if not dialogue.strip():
                    continue

                assets.append(
                    AudioAssetSpec(
                        asset_id=(
                            f"{scene.scene_id}"
                            f"_dialogue_{index}"
                        ),
                        story_id=(
                            production.production_id
                            .replace(
                                "production_",
                                "",
                                1,
                            )
                        ),
                        production_id=(
                            production.production_id
                        ),
                        scene_id=scene.scene_id,
                        audio_type="dialogue",
                        text=dialogue,
                        language="ta",
                        priority=2,
                    )
                )

            # ----------------------------------------------
            # Music
            # ----------------------------------------------

            if scene.music_mood:

                assets.append(
                    AudioAssetSpec(
                        asset_id=(
                            f"{scene.scene_id}_music"
                        ),
                        story_id=(
                            production.production_id
                            .replace(
                                "production_",
                                "",
                                1,
                            )
                        ),
                        production_id=(
                            production.production_id
                        ),
                        scene_id=scene.scene_id,
                        audio_type="music",
                        mood=scene.music_mood,
                        duration_seconds=(
                            scene.duration_seconds
                        ),
                        priority=3,
                    )
                )

            # ----------------------------------------------
            # Sound Effects
            # ----------------------------------------------

            for index, effect in enumerate(
                scene.sound_effects,
                start=1,
            ):

                if not effect.strip():
                    continue

                assets.append(
                    AudioAssetSpec(
                        asset_id=(
                            f"{scene.scene_id}"
                            f"_sfx_{index}"
                        ),
                        story_id=(
                            production.production_id
                            .replace(
                                "production_",
                                "",
                                1,
                            )
                        ),
                        production_id=(
                            production.production_id
                        ),
                        scene_id=scene.scene_id,
                        audio_type="sound_effect",
                        sound_description=effect,
                        priority=4,
                    )
                )

        return assets
