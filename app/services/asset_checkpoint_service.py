import hashlib
import json
import math
import os
import re
import subprocess
import tempfile

from pathlib import Path
from typing import Any

from PIL import Image

from app.services.ffmpeg_service import FFmpegService


class AssetCheckpointError(Exception):
    """Raised when an asset checkpoint is invalid or corrupted."""


class AssetCheckpointService:
    """
    Stores and retrieves validated image/audio asset checkpoints.

    Each production and asset receives an isolated checkpoint.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        root_dir: str | Path = "data/checkpoints/assets",
    ):
        self.root_dir = Path(root_dir)

    @staticmethod
    def _validate_identifier(value: str, label: str) -> str:
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]+", value
        ):
            raise ValueError(f"Invalid {label}: {value!r}")

        return value

    @staticmethod
    def fingerprint_asset(
        asset: Any,
        fingerprint_context: dict | None = None,
    ) -> str:
        """Generate a stable fingerprint from asset and provider settings."""

        if hasattr(asset, "model_dump"):
            asset_payload = asset.model_dump(mode="json")
        elif isinstance(asset, dict):
            asset_payload = asset
        else:
            raise TypeError(
                "Asset must be a Pydantic model or dictionary."
            )

        payload = {
            "asset": asset_payload,
            "fingerprint_context": fingerprint_context or {},
        }

        canonical = json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    def _checkpoint_path(
        self,
        production_id: str,
        asset_id: str,
    ) -> Path:
        production_id = self._validate_identifier(
            production_id, "production_id"
        )
        asset_id = self._validate_identifier(
            asset_id, "asset_id"
        )

        return (
            self.root_dir
            / production_id
            / f"{asset_id}.json"
        )

    @staticmethod
    def _validate_mp3(path: Path) -> bool:
        """Validate MP3 readability and duration using FFprobe."""

        try:
            ffprobe_path = FFmpegService.resolve_ffprobe()
            result = subprocess.run(
                [
                    ffprobe_path,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )

            duration = float(result.stdout.strip())

            return math.isfinite(duration) and duration > 0

        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
        ):
            return False

    @staticmethod
    def validate_asset_file(file_path: str | Path) -> bool:
        """
        Check whether a generated asset exists and is readable.

        Supported formats:
        - PNG
        - WAV
        - MP3
        - TXT (mock providers)
        """

        path = Path(file_path)

        if not path.is_file():
            return False

        try:
            if path.stat().st_size <= 0:
                return False

            suffix = path.suffix.lower()

            if suffix == ".png":
                with Image.open(path) as image:
                    image.verify()

                return True

            if suffix == ".wav":
                import wave

                with wave.open(str(path), "rb") as audio:
                    return (
                        audio.getnchannels() > 0
                        and audio.getframerate() > 0
                        and audio.getnframes() > 0
                    )

            if suffix == ".mp3":
                return AssetCheckpointService._validate_mp3(path)

            if suffix == ".txt":
                return bool(
                    path.read_text(encoding="utf-8").strip()
                )

            return False

        except Exception:
            return False

    def load_asset(
        self,
        production_id: str,
        asset: Any,
        fingerprint_context: dict | None = None,
    ) -> str | None:
        """
        Return cached file path when fingerprint and file are valid.
        Otherwise return None.
        """

        if isinstance(asset, dict):
            asset_id = asset.get("asset_id")
        else:
            asset_id = getattr(asset, "asset_id", None)

        if not asset_id:
            raise ValueError("Asset must contain asset_id.")

        checkpoint_path = self._checkpoint_path(
            production_id,
            asset_id,
        )

        if not checkpoint_path.is_file():
            return None

        try:
            data = json.loads(
                checkpoint_path.read_text(encoding="utf-8")
            )

            if data.get("schema_version") != self.SCHEMA_VERSION:
                return None

            if data.get("production_id") != production_id:
                return None

            if data.get("asset_id") != asset_id:
                return None

            expected_fingerprint = self.fingerprint_asset(
                asset,
                fingerprint_context,
            )

            if data.get("fingerprint") != expected_fingerprint:
                return None

            file_path = data.get("file_path")

            if not isinstance(file_path, str) or not file_path:
                return None

            if not self.validate_asset_file(file_path):
                return None

            return file_path

        except (
            OSError,
            json.JSONDecodeError,
            TypeError,
            ValueError,
        ):
            return None

    def save_asset(
        self,
        production_id: str,
        asset: Any,
        file_path: str | Path,
        fingerprint_context: dict | None = None,
    ) -> Path:
        """Validate generated file and atomically save its checkpoint."""

        if isinstance(asset, dict):
            asset_id = asset.get("asset_id")
        else:
            asset_id = getattr(asset, "asset_id", None)

        if not asset_id:
            raise ValueError("Asset must contain asset_id.")

        if not self.validate_asset_file(file_path):
            raise AssetCheckpointError(
                f"Generated asset is missing or invalid: {file_path}"
            )

        checkpoint_path = self._checkpoint_path(
            production_id,
            asset_id,
        )

        checkpoint_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "production_id": production_id,
            "asset_id": asset_id,
            "fingerprint": self.fingerprint_asset(
                asset,
                fingerprint_context,
            ),
            "file_path": str(Path(file_path).resolve()),
        }

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=checkpoint_path.parent,
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

                json.dump(
                    payload,
                    temporary_file,
                    ensure_ascii=False,
                    indent=2,
                )

                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(
                temporary_path,
                checkpoint_path,
            )

        except OSError as exc:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

            raise AssetCheckpointError(
                f"Could not save asset checkpoint: {exc}"
            ) from exc

        return checkpoint_path

    def invalidate_asset(
        self,
        production_id: str,
        asset_id: str,
    ) -> bool:
        """Remove one asset checkpoint without deleting its media file."""

        checkpoint_path = self._checkpoint_path(
            production_id,
            asset_id,
        )

        if not checkpoint_path.exists():
            return False

        checkpoint_path.unlink()
        return True
