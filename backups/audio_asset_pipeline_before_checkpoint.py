from dataclasses import dataclass

from app.schemas.audio_asset import (
    AudioAssetSpec,
    AudioManifestEntry,
)
from app.services.audio_duration import get_wav_duration


@dataclass
class AudioPipelineResult:
    success: bool
    assets: list[AudioManifestEntry]
    errors: list[str]


class AudioAssetPipeline:
    """
    Executes audio asset generation and records the actual
    generated audio duration.
    """

    def __init__(
        self,
        audio_provider,
    ):
        self.audio_provider = audio_provider

    def process(
        self,
        assets: list[AudioAssetSpec],
    ) -> AudioPipelineResult:

        generated: list[AudioManifestEntry] = []
        errors: list[str] = []

        provider_name = (
            self.audio_provider.__class__.__name__
        )

        for asset in assets:

            try:
                file_path = self.audio_provider.generate(
                    asset
                )

                actual_duration = None

                # Only WAV duration is analyzed here.
                # Other providers can be extended later.
                if file_path.lower().endswith(".wav"):
                    actual_duration = round(
                        get_wav_duration(file_path),
                        3,
                    )

                generated.append(
                    AudioManifestEntry(
                        asset_id=asset.asset_id,
                        story_id=asset.story_id,
                        production_id=asset.production_id,
                        scene_id=asset.scene_id,
                        audio_type=asset.audio_type,
                        status="generated",
                        provider=provider_name,
                        text=asset.text,
                        character_id=asset.character_id,
                        voice_id=asset.voice_id,
                        language=asset.language,
                        duration_seconds=actual_duration,
                        file_path=file_path,
                        error=None,
                    )
                )

            except Exception as exc:

                errors.append(
                    f"{asset.asset_id}: {exc}"
                )

                generated.append(
                    AudioManifestEntry(
                        asset_id=asset.asset_id,
                        story_id=asset.story_id,
                        production_id=asset.production_id,
                        scene_id=asset.scene_id,
                        audio_type=asset.audio_type,
                        status="failed",
                        provider=provider_name,
                        text=asset.text,
                        character_id=asset.character_id,
                        voice_id=asset.voice_id,
                        language=asset.language,
                        duration_seconds=None,
                        file_path=None,
                        error=str(exc),
                    )
                )

        return AudioPipelineResult(
            success=len(errors) == 0,
            assets=generated,
            errors=errors,
        )
