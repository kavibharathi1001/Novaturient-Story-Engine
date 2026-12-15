import json

import pytest

from pydantic import ValidationError

from app.schemas.production_story import ProductionStory
from app.services.checkpoint_service import (
    CheckpointError,
    CheckpointService,
)


def build_production():
    return ProductionStory(
        production_id="production_test",
        title="Test Story",
        tamil_title="சோதனைக் கதை",
        target_duration_minutes=1,
        language="ta",
        characters=["C1"],
        scenes=[],
        global_visual_style="2D cartoon",
        narration_style="Tamil narration",
        music_style="Gentle music",
    )


def test_checkpoint_save_and_load(tmp_path):
    service = CheckpointService(tmp_path)
    production = build_production()

    fingerprint = service.fingerprint_request(
        {"text": "Original story", "rights_confirmed": True}
    )

    service.save(
        production_id=production.production_id,
        stage="screenplay",
        request_fingerprint=fingerprint,
        model=production,
    )

    restored = service.load(
        production_id=production.production_id,
        stage="screenplay",
        request_fingerprint=fingerprint,
        model_type=ProductionStory,
    )

    assert isinstance(restored, ProductionStory)
    assert restored == production


def test_checkpoint_rejects_changed_request(tmp_path):
    service = CheckpointService(tmp_path)
    production = build_production()

    original_fingerprint = service.fingerprint_request(
        {"text": "Original story"}
    )

    changed_fingerprint = service.fingerprint_request(
        {"text": "Changed story"}
    )

    service.save(
        production_id=production.production_id,
        stage="screenplay",
        request_fingerprint=original_fingerprint,
        model=production,
    )

    restored = service.load(
        production_id=production.production_id,
        stage="screenplay",
        request_fingerprint=changed_fingerprint,
        model_type=ProductionStory,
    )

    assert restored is None


def test_missing_checkpoint_returns_none(tmp_path):
    service = CheckpointService(tmp_path)

    result = service.load(
        production_id="production_missing",
        stage="source",
        request_fingerprint="a" * 64,
        model_type=ProductionStory,
    )

    assert result is None


def test_corrupted_checkpoint_raises_error(tmp_path):
    service = CheckpointService(tmp_path)

    path = tmp_path / "production_test" / "screenplay.json"
    path.parent.mkdir(parents=True)
    path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(CheckpointError):
        service.load(
            production_id="production_test",
            stage="screenplay",
            request_fingerprint="a" * 64,
            model_type=ProductionStory,
        )


def test_invalid_payload_fails_pydantic_validation(tmp_path):
    service = CheckpointService(tmp_path)

    path = tmp_path / "production_test" / "screenplay.json"
    path.parent.mkdir(parents=True)

    envelope = {
        "schema_version": 1,
        "stage": "screenplay",
        "production_id": "production_test",
        "request_fingerprint": "a" * 64,
        "payload": {"unexpected_field": "invalid"},
    }

    path.write_text(
        json.dumps(envelope),
        encoding="utf-8",
    )

    with pytest.raises(CheckpointError):
        service.load(
            production_id="production_test",
            stage="screenplay",
            request_fingerprint="a" * 64,
            model_type=ProductionStory,
        )


def test_invalid_production_id_is_rejected(tmp_path):
    service = CheckpointService(tmp_path)

    with pytest.raises(ValueError):
        service.load(
            production_id="../outside",
            stage="screenplay",
            request_fingerprint="a" * 64,
            model_type=ProductionStory,
        )
