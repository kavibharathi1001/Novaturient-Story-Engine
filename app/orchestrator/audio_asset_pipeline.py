from dataclasses import dataclass
from pathlib import Path

from app.schemas.audio_asset import (
    AudioAssetSpec,
    AudioManifestEntry,
)
from app.services.audio_duration import get_audio_duration
from app.services.asset_checkpoint_service import (
    AssetCheckpointService,
)


@dataclass
class AudioPipelineResult:
    success: bool
    assets: list[AudioManifestEntry]
    errors: list[str]


class AudioAssetPipeline:
    """
    Generates audio assets with checkpoint reuse.

    Existing valid audio is reused when both the asset
    specification and provider configuration match.
    """

    def __init__(
        self,
        audio_provider,
        checkpoint_service=None,
    ):
        self.audio_provider = audio_provider

        self.checkpoint_service = (
            checkpoint_service
            if checkpoint_service is not None
            else AssetCheckpointService()
        )

 
    def _provider_context(self) -> dict:
        """Capture JSON-safe settings that affect generated audio."""

        provider = self.audio_provider

        context = {
            "provider": getattr(
                provider,
                "name",
                provider.__class__.__name__,
            ),
            "provider_class": (
                f"{provider.__class__.__module__}."
                f"{provider.__class__.__qualname__}"
            ),
        }

        # Piper's voice attribute is a loaded PiperVoice object,
        # not a JSON-serializable configuration value.
        attributes = (
            ("rate", "rate"),
            ("volume", "volume"),
            ("pitch", "pitch"),
        )

        for attribute, context_key in attributes:
            value = getattr(provider, attribute, None)

            if value is not None and isinstance(
                value,
                (str, int, float, bool),
            ):
                context[context_key] = value

        # Preserve the voice identifier for providers where
        # voice is a simple string, such as Edge TTS.
        voice = getattr(provider, "voice", None)

        if isinstance(voice, (str, int, float, bool)):
            context["voice"] = voice

        model_path = getattr(provider, "model_path", None)

        if model_path is not None:
            model_path = Path(model_path)

            context["model_path"] = str(
                model_path.resolve()
            )

            if model_path.is_file():
                stat = model_path.stat()

                context["model_size"] = stat.st_size
                context["model_mtime_ns"] = stat.st_mtime_ns

        return context

    def _actual_duration(self, file_path: str):
        suffix = Path(file_path).suffix.lower()

        if suffix not in {".wav", ".mp3"}:
            return None

        return round(
            get_audio_duration(file_path),
            3,
        )

    SPEECH_AUDIO_TYPES = {"narration", "dialogue"}

    @classmethod
    def _is_speech_asset(cls, asset: AudioAssetSpec) -> bool:
        return asset.audio_type in cls.SPEECH_AUDIO_TYPES

    def process(
        self,
        assets: list[AudioAssetSpec],
    ) -> AudioPipelineResult:

        generated: list[AudioManifestEntry] = []
        errors: list[str] = []

        provider_name = getattr(
            self.audio_provider,
            "name",
            self.audio_provider.__class__.__name__,
        )

        provider_context = self._provider_context()

        for asset in assets:
            if not self._is_speech_asset(asset):
                generated.append(
                    AudioManifestEntry(
                        asset_id=asset.asset_id,
                        story_id=asset.story_id,
                        production_id=asset.production_id,
                        scene_id=asset.scene_id,
                        audio_type=asset.audio_type,
                        status="skipped",
                        provider="deferred",
                        text=asset.text,
                        character_id=asset.character_id,
                        voice_id=asset.voice_id,
                        language=asset.language,
                        duration_seconds=None,
                        file_path=None,
                        error=None,
                    )
                )
                continue

            if not asset.text or not asset.text.strip():
                error_message = (
                    f"Audio asset '{asset.asset_id}' does not contain text."
                )
                errors.append(f"{asset.asset_id}: {error_message}")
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
                        error=error_message,
                    )
                )
                continue

            try:
                file_path = (
                    self.checkpoint_service.load_asset(
                        production_id=asset.production_id,
                        asset=asset,
                        fingerprint_context=provider_context,
                    )
                )

                if file_path is None:
                    file_path = self.audio_provider.generate(
                        asset
                    )

                    if not self.checkpoint_service.validate_asset_file(
                        file_path
                    ):
                        raise ValueError(
                            "Audio provider produced an invalid asset: "
                            f"{file_path}"
                        )

                    self.checkpoint_service.save_asset(
                        production_id=asset.production_id,
                        asset=asset,
                        file_path=file_path,
                        fingerprint_context=provider_context,
                    )

                actual_duration = self._actual_duration(
                    file_path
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