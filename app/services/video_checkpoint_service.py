from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile

from pathlib import Path
from typing import Any

from app.services.ffmpeg_service import FFmpegService


class VideoCheckpointError(Exception):
    """Raised when a video checkpoint cannot be saved."""


class VideoCheckpointService:
    """
    Stores and retrieves validated scene-video checkpoints.

    Each production and scene receives an isolated checkpoint.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        root_dir: str | Path = "data/checkpoints/video_assets",
        ffprobe_path: str | None = None,
    ) -> None:
        self.root_dir = Path(root_dir)
        self.ffprobe_path = ffprobe_path or FFmpegService.resolve_ffprobe()

    @staticmethod
    def _validate_identifier(value: str, label: str) -> str:
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]+", value
        ):
            raise ValueError(f"Invalid {label}: {value!r}")

        return value

    def _checkpoint_path(
        self,
        production_id: str,
        scene_id: str,
    ) -> Path:
        production_id = self._validate_identifier(
            production_id, "production_id"
        )

        scene_id = self._validate_identifier(
            scene_id, "scene_id"
        )

        return (
            self.root_dir
            / production_id
            / f"{scene_id}.json"
        )

    @staticmethod
    def _file_hash(file_path: str | Path) -> str:
        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Source media file not found: {path}"
            )

        digest = hashlib.sha256()

        with path.open("rb") as file:
            for chunk in iter(
                lambda: file.read(1024 * 1024), b""
            ):
                digest.update(chunk)

        return digest.hexdigest()

    def fingerprint_scene(
        self,
        *,
        image_path: str | Path,
        audio_path: str | Path,
        settings: dict[str, Any],
    ) -> str:
        payload = {
            "image_hash": self._file_hash(image_path),
            "audio_hash": self._file_hash(audio_path),
            "settings": settings,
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
    def fingerprint_final(
        self,
        *,
        scene_video_paths: list[str | Path],
        settings: dict[str, Any],
    ) -> str:
        if not scene_video_paths:
            raise ValueError(
                "At least one scene video is required."
            )

        payload = {
            "scene_video_hashes": [
                self._file_hash(path)
                for path in scene_video_paths
            ],
            "settings": settings,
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

    def _final_checkpoint_path(
        self,
        production_id: str,
    ) -> Path:
        production_id = self._validate_identifier(
            production_id,
            "production_id",
        )

        return (
            self.root_dir
            / production_id
            / "final.json"
        )

    def load_final(
        self,
        production_id: str,
        fingerprint: str,
    ) -> str | None:
        checkpoint_path = self._final_checkpoint_path(
            production_id
        )

        if not checkpoint_path.is_file():
            return None

        try:
            data = json.loads(
                checkpoint_path.read_text(
                    encoding="utf-8"
                )
            )

            if data.get("schema_version") != self.SCHEMA_VERSION:
                return None

            if data.get("production_id") != production_id:
                return None

            if data.get("fingerprint") != fingerprint:
                return None

            video_path = data.get("video_path")

            if not isinstance(video_path, str) or not video_path:
                return None

            if not self.validate_video(video_path):
                return None

            return video_path

        except (
            OSError,
            json.JSONDecodeError,
            TypeError,
            ValueError,
        ):
            return None

    def save_final(
        self,
        production_id: str,
        fingerprint: str,
        video_path: str | Path,
    ) -> Path:
        if not self.validate_video(video_path):
            raise VideoCheckpointError(
                f"Generated final video is invalid: {video_path}"
            )

        checkpoint_path = self._final_checkpoint_path(
            production_id
        )

        checkpoint_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "production_id": production_id,
            "fingerprint": fingerprint,
            "video_path": str(
                Path(video_path).resolve()
            ),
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

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    payload,
                    temporary_file,
                    ensure_ascii=False,
                    indent=2,
                )

                temporary_file.flush()
                os.fsync(
                    temporary_file.fileno()
                )

            os.replace(
                temporary_path,
                checkpoint_path,
            )

        except OSError as exc:
            if (
                temporary_path
                and temporary_path.exists()
            ):
                temporary_path.unlink(
                    missing_ok=True
                )

            raise VideoCheckpointError(
                f"Could not save final video checkpoint: {exc}"
            ) from exc

        return checkpoint_path

    def validate_video(
        self,
        file_path: str | Path,
    ) -> bool:
        path = Path(file_path)

        if not path.is_file():
            return False

        if path.suffix.lower() != ".mp4":
            return False

        try:
            if path.stat().st_size <= 0:
                return False

            result = subprocess.run(
                [
                    self.ffprobe_path,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "json",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )

            metadata = json.loads(result.stdout)

            duration = float(
                metadata["format"]["duration"]
            )

            streams = metadata.get("streams", [])

            has_video = any(
                stream.get("codec_type") == "video"
                for stream in streams
            )

            has_audio = any(
                stream.get("codec_type") == "audio"
                for stream in streams
            )

            return (
                math.isfinite(duration)
                and duration > 0
                and has_video
                and has_audio
            )

        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            json.JSONDecodeError,
        ):
            return False

    def load_scene(
        self,
        production_id: str,
        scene_id: str,
        fingerprint: str,
    ) -> str | None:
        checkpoint_path = self._checkpoint_path(
            production_id,
            scene_id,
        )

        if not checkpoint_path.is_file():
            return None

        try:
            data = json.loads(
                checkpoint_path.read_text(
                    encoding="utf-8"
                )
            )

            if data.get("schema_version") != self.SCHEMA_VERSION:
                return None

            if data.get("production_id") != production_id:
                return None

            if data.get("scene_id") != scene_id:
                return None

            if data.get("fingerprint") != fingerprint:
                return None

            video_path = data.get("video_path")

            if not isinstance(video_path, str) or not video_path:
                return None

            if not self.validate_video(video_path):
                return None

            return video_path

        except (
            OSError,
            json.JSONDecodeError,
            TypeError,
            ValueError,
        ):
            return None

    def save_scene(
        self,
        production_id: str,
        scene_id: str,
        fingerprint: str,
        video_path: str | Path,
    ) -> Path:
        if not self.validate_video(video_path):
            raise VideoCheckpointError(
                f"Generated scene video is invalid: {video_path}"
            )

        checkpoint_path = self._checkpoint_path(
            production_id,
            scene_id,
        )

        checkpoint_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "production_id": production_id,
            "scene_id": scene_id,
            "fingerprint": fingerprint,
            "video_path": str(
                Path(video_path).resolve()
            ),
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

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    payload,
                    temporary_file,
                    ensure_ascii=False,
                    indent=2,
                )

                temporary_file.flush()
                os.fsync(
                    temporary_file.fileno()
                )

            os.replace(
                temporary_path,
                checkpoint_path,
            )

        except OSError as exc:
            if (
                temporary_path
                and temporary_path.exists()
            ):
                temporary_path.unlink(
                    missing_ok=True
                )

            raise VideoCheckpointError(
                f"Could not save video checkpoint: {exc}"
            ) from exc

        return checkpoint_path