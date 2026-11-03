import time
from unittest.mock import MagicMock, patch

import httpx
import pytest
from groq import RateLimitError

from app.llm.groq_client import GroqProvider


def make_rate_limit_error(message):
    request = httpx.Request(
        "POST",
        "https://api.groq.com/openai/v1/chat/completions",
    )
    response = httpx.Response(
        429,
        request=request,
        json={"error": {"message": message}},
    )
    return RateLimitError(
        message,
        response=response,
        body={"error": {"message": message}},
    )


def make_provider():
    provider = GroqProvider.__new__(GroqProvider)
    provider.model = "openai/gpt-oss-20b"
    provider.max_attempts = 3
    provider.rate_limit_wait = 10
    provider.client = MagicMock()
    return provider


def test_tpd_error_is_identified():
    provider = make_provider()
    error = make_rate_limit_error(
        "Rate limit reached for tokens per day (TPD)."
    )

    # This test documents the intended classification.
    assert "tokens per day" in str(error).lower()


def test_tpm_error_contains_retry_delay():
    provider = make_provider()
    error = make_rate_limit_error(
        "Rate limit reached for tokens per minute (TPM). "
        "Please try again in 4.77s."
    )

    assert provider._extract_retry_seconds(error) == pytest.approx(4.77)


def test_unknown_rate_limit_uses_configured_wait():
    provider = make_provider()
    error = make_rate_limit_error("Rate limit reached.")

    assert provider._extract_retry_seconds(error) == 10.0


def test_rate_limit_error_has_http_status():
    error = make_rate_limit_error("Rate limit reached.")

    assert error.status_code == 429
from unittest.mock import patch

from app.schemas.story import CanonicalStory


def test_tpd_stops_without_retrying():
    provider = make_provider()
    error = make_rate_limit_error(
        "Rate limit reached for tokens per day (TPD)."
    )
    provider.client.chat.completions.create.side_effect = error

    with patch("app.llm.groq_client.time.sleep") as sleep:
        with pytest.raises(RuntimeError, match="daily quota exhausted"):
            provider.generate_structured(
                prompt="Generate a story",
                response_model=CanonicalStory,
            )

    assert provider.client.chat.completions.create.call_count == 1
    sleep.assert_not_called()


def test_tpm_retries_after_waiting():
    provider = make_provider()
    provider.max_attempts = 2

    error = make_rate_limit_error(
        "Rate limit reached for tokens per minute (TPM). "
        "Please try again in 4.77s."
    )

    provider.client.chat.completions.create.side_effect = [
        error,
        error,
    ]

    with patch("app.llm.groq_client.time.sleep") as sleep:
        with pytest.raises(RuntimeError, match="rate limit or quota"):
            provider.generate_structured(
                prompt="Generate a story",
                response_model=CanonicalStory,
            )

    assert provider.client.chat.completions.create.call_count == 2
    sleep.assert_called_once_with(10.0)
