from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from groq import BadRequestError
from pydantic import BaseModel, ValidationError

from app.llm.groq_client import GroqProvider


class TinyResponse(BaseModel):
    value: str


def make_provider():
    provider = GroqProvider.__new__(GroqProvider)
    provider.model = "openai/gpt-oss-20b"
    provider.max_attempts = 3
    provider.rate_limit_wait = 10
    provider.client = MagicMock()
    return provider


def make_json_schema_error():
    request = httpx.Request(
        "POST",
        "https://api.groq.com/openai/v1/chat/completions",
    )
    response = httpx.Response(
        400,
        request=request,
        json={
            "error": {
                "message": "Failed to validate JSON.",
                "code": "json_validate_failed",
            }
        },
    )
    return BadRequestError(
        "json_validate_failed",
        response=response,
        body={
            "error": {
                "message": "Failed to validate JSON.",
                "code": "json_validate_failed",
            }
        },
    )


def make_success_response(content):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(
                    content=content,
                    refusal=None,
                ),
            )
        ],
        usage=None,
    )


def test_json_object_fallback_returns_validated_model():
    provider = make_provider()

    provider.client.chat.completions.create.side_effect = [
        make_json_schema_error(),
        make_success_response('{"value": "success"}'),
    ]

    result = provider.generate_structured(
        prompt="Return a value",
        response_model=TinyResponse,
    )

    assert isinstance(result, TinyResponse)
    assert result.value == "success"

    calls = provider.client.chat.completions.create.call_args_list

    assert len(calls) == 2

    assert calls[0].kwargs["response_format"]["type"] == "json_schema"
    assert calls[1].kwargs["response_format"] == {
        "type": "json_object"
    }


def test_json_object_fallback_still_requires_pydantic_validation():
    provider = make_provider()

    provider.client.chat.completions.create.side_effect = [
        make_json_schema_error(),
        make_success_response('{"unexpected": "field"}'),
    ]

    with pytest.raises(ValidationError):
        provider.generate_structured(
            prompt="Return a value",
            response_model=TinyResponse,
        )

    assert provider.client.chat.completions.create.call_count == 2


def test_json_object_fallback_provider_error_stops_safely():
    provider = make_provider()

    provider.client.chat.completions.create.side_effect = [
        make_json_schema_error(),
        make_json_schema_error(),
    ]

    with pytest.raises(
        RuntimeError,
        match="rejected both strict JSON Schema and JSON Object Mode",
    ) as exc_info:
        provider.generate_structured(
            prompt="Return a value",
            response_model=TinyResponse,
        )

    assert "json_validate_failed" in str(exc_info.value)
    assert provider.client.chat.completions.create.call_count == 2


def test_json_object_fallback_injects_nested_schema_guide_into_prompt():
    import json
    from app.schemas.story import CanonicalStory

    provider = make_provider()
    valid_story = {
        "metadata": {
            "story_id": "story_001",
            "title": "Kind Grandmother",
            "tamil_title": "அன்பான பாட்டி",
            "language": "ta",
            "age_group": "6-8",
            "category": "folktale",
            "tags": ["kindness"],
            "estimated_duration_minutes": 1,
        },
        "source": {
            "source_id": "src_001",
            "source_type": "original",
            "url": None,
            "title": None,
            "author": None,
            "publisher": None,
            "language": "ta",
            "fetched_at": None,
            "content_hash": None,
        },
        "rights": {
            "status": "ALLOWED",
            "reason": "Original",
            "license_name": None,
            "attribution_required": False,
            "attribution_text": None,
            "human_review_required": False,
        },
        "characters": [],
        "scenes": [],
        "learning": {
            "moral": None,
            "values": [],
            "vocabulary": [],
            "quiz": [],
        },
        "content_warnings": [],
        "created_by": "Kadhai Koodu Story Factory",
        "schema_version": "1.0.0",
    }

    provider.client.chat.completions.create.side_effect = [
        make_json_schema_error(),
        make_success_response(json.dumps(valid_story)),
    ]

    result = provider.generate_structured(
        prompt="Generate CanonicalStory",
        response_model=CanonicalStory,
    )

    assert isinstance(result, CanonicalStory)
    calls = provider.client.chat.completions.create.call_args_list
    assert len(calls) == 2

    fallback_messages = calls[1].kwargs["messages"]
    assert fallback_messages[0]["role"] == "system"
    assert "JSON" in fallback_messages[0]["content"]
    fallback_prompt = fallback_messages[-1]["content"]
    assert "REQUIRED JSON STRUCTURE (CanonicalStory):" in fallback_prompt
    assert "NO extra keys allowed" in fallback_prompt
    for key in (
        "metadata",
        "source",
        "rights",
        "characters",
        "scenes",
        "learning",
        "content_warnings",
        "created_by",
        "schema_version",
    ):
        assert key in fallback_prompt
    assert "- StoryMetadata:" in fallback_prompt
    assert "- Scene:" in fallback_prompt


def test_strict_schema_forces_required_and_additional_properties_on_defaults():
    import json
    from app.schemas.production_story import SceneSkeleton

    provider = make_provider()
    valid_skeleton = {
        "production_id": "production_001",
        "title": "Test",
        "tamil_title": "சோதனை",
        "target_duration_minutes": 2,
        "language": "ta",
        "characters": ["paati"],
        "global_visual_style": "2D storybook",
        "narration_style": "Warm",
        "music_style": "Gentle",
        "scenes": [
            {
                "scene_id": "scene_001",
                "order": 1,
                "duration_seconds": 15,
                "title": "காட்சி 1",
                "purpose": "Opening",
                "location": "Village",
                "characters": ["paati"],
                "beat_summary": "Paati wakes up.",
            }
        ],
    }

    provider.client.chat.completions.create.return_value = make_success_response(
        json.dumps(valid_skeleton)
    )

    result = provider.generate_structured(
        prompt="Plan scenes",
        response_model=SceneSkeleton,
    )
    assert isinstance(result, SceneSkeleton)
    assert result.scenes[0].emotional_tone == "warm"
    assert result.scenes[0].transition_hint == "fade_out"

    sent_schema = (
        provider.client.chat.completions.create.call_args.kwargs["response_format"]["json_schema"]["schema"]
    )
    assert sent_schema["additionalProperties"] is False
    assert set(sent_schema["required"]) == set(sent_schema["properties"].keys())

    beat_schema = sent_schema["$defs"]["SceneBeatOutline"]
    assert beat_schema["additionalProperties"] is False
    assert "emotional_tone" in beat_schema["required"]
    assert "transition_hint" in beat_schema["required"]
    assert set(beat_schema["required"]) == set(beat_schema["properties"].keys())
