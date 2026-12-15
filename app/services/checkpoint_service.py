from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile

from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError


T = TypeVar("T", bound=BaseModel)


class CheckpointError(Exception):
    """Raised when a checkpoint cannot be safely read or written."""


class CheckpointService:
    """Save and restore validated production-stage checkpoints."""

    SCHEMA_VERSION = 1
    ALLOWED_STAGES = {"source", "screenplay"}

    def __init__(self, root_dir="data/checkpoints"):
        self.root_dir = Path(root_dir)

    @staticmethod
    def fingerprint_request(request) -> str:
        """Create a stable SHA-256 fingerprint of a request."""

        if isinstance(request, BaseModel):
            data = request.model_dump(mode="json")
        elif isinstance(request, dict):
            data = request
        else:
            raise TypeError(
                "Request must be a Pydantic model or dictionary."
            )

        serialized = json.dumps(
            data,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

    def _checkpoint_path(self, production_id: str, stage: str) -> Path:
        if stage not in self.ALLOWED_STAGES:
            raise ValueError(f"Unsupported checkpoint stage: {stage}")

        if not production_id or not re.fullmatch(
            r"[A-Za-z0-9_-]+", production_id
        ):
            raise ValueError("Invalid production_id.")

        return self.root_dir / production_id / f"{stage}.json"

    def save(
        self,
        *,
        production_id: str,
        stage: str,
        request_fingerprint: str,
        model: BaseModel,
    ) -> Path:
        """Atomically save a Pydantic model as a checkpoint."""

        if not isinstance(model, BaseModel):
            raise TypeError("Checkpoint data must be a Pydantic model.")

        if not re.fullmatch(r"[a-f0-9]{64}", request_fingerprint):
            raise ValueError("Invalid request fingerprint.")

        path = self._checkpoint_path(production_id, stage)
        path.parent.mkdir(parents=True, exist_ok=True)

        envelope = {
            "schema_version": self.SCHEMA_VERSION,
            "stage": stage,
            "production_id": production_id,
            "request_fingerprint": request_fingerprint,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "payload": model.model_dump(mode="json"),
        }

        serialized = json.dumps(
            envelope,
            ensure_ascii=False,
            indent=2,
        )

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_file.write(serialized)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
                temporary_path = Path(temporary_file.name)

            os.replace(temporary_path, path)

        except OSError as exc:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

            raise CheckpointError(
                f"Could not save {stage} checkpoint: {exc}"
            ) from exc

        return path

    def load(
        self,
        *,
        production_id: str,
        stage: str,
        request_fingerprint: str,
        model_type: type[T],
    ) -> T | None:
        """
        Restore a checkpoint.

        Returns None when the checkpoint is missing or belongs to
        a different request. Raises CheckpointError when corrupted.
        """

        path = self._checkpoint_path(production_id, stage)

        if not path.is_file():
            return None

        try:
            with path.open("r", encoding="utf-8") as file:
                envelope = json.load(file)

        except (OSError, json.JSONDecodeError) as exc:
            raise CheckpointError(
                f"Checkpoint is unreadable: {path}"
            ) from exc

        if not isinstance(envelope, dict):
            raise CheckpointError("Checkpoint envelope must be an object.")

        if envelope.get("schema_version") != self.SCHEMA_VERSION:
            return None

        if envelope.get("stage") != stage:
            raise CheckpointError("Checkpoint stage does not match.")

        if envelope.get("production_id") != production_id:
            return None

        if envelope.get("request_fingerprint") != request_fingerprint:
            return None

        payload = envelope.get("payload")

        if not isinstance(payload, dict):
            raise CheckpointError("Checkpoint payload is invalid.")

        try:
            return model_type.model_validate(payload)

        except ValidationError as exc:
            raise CheckpointError(
                f"Checkpoint failed {model_type.__name__} validation."
            ) from exc
