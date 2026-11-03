from app.schemas.audio_asset import (
    AudioManifest,
    AudioManifestEntry,
)


class AudioManifestBuilder:
    """
    Builds the final audio manifest.
    """

    def build(
        self,
        story_id: str,
        production_id: str,
        assets: list[AudioManifestEntry],
    ) -> AudioManifest:

        return AudioManifest(
            story_id=story_id,
            production_id=production_id,
            assets=assets,
        )
