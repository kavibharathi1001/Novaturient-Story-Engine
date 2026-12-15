from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.llm.groq_client import GroqProvider
from app.llm.tpm_limiter import SlidingWindowTPMLimiter


class FakeClock:
    def __init__(self, initial: float = 0.0) -> None:
        self.now = initial
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_requests_within_5000_tpm_proceed_without_waiting():
    fake = FakeClock(initial=100.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=5000,
        window_seconds=60.0,
        soft_limit_ratio=1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    waited_1 = limiter.acquire(2200)
    waited_2 = limiter.acquire(2500)

    assert waited_1 == 0.0
    assert waited_2 == 0.0
    assert fake.sleeps == []
    assert limiter.current_usage() == 4700


def test_exceeding_budget_waits_exact_seconds_until_oldest_expires():
    fake = FakeClock(initial=10.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=5000,
        window_seconds=60.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    assert limiter.acquire(3500) == 0.0
    fake.now = 25.0

    # Remaining budget is 1500; requesting 2000 must wait until 10.0 + 60.0 + 0.25 = 70.25.
    waited = limiter.acquire(2000)
    expected_wait = (10.0 + 60.0) - 25.0 + 0.25
    assert waited == pytest.approx(expected_wait)
    assert fake.sleeps == [pytest.approx(expected_wait)]
    assert limiter.current_usage() == 2000


def test_reconcile_updates_window_with_actual_usage():
    fake = FakeClock(initial=0.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=5000,
        window_seconds=60.0,
        soft_limit_ratio=1.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    res_id, waited = limiter.acquire_slot(4000)
    assert waited == 0.0
    assert limiter.current_usage() == 4000

    # Actual Groq usage was only 1800 tokens -> second 2800-token request fits without sleeping.
    limiter.reconcile(res_id, 1800)
    assert limiter.current_usage() == 1800

    waited_2 = limiter.acquire(2800)
    assert waited_2 == 0.0
    assert fake.sleeps == []
    assert limiter.current_usage() == 4600


def test_single_request_larger_than_budget_waits_for_clear_window_without_deadlock():
    fake = FakeClock(initial=0.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=5000,
        window_seconds=60.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    est_small = limiter.estimate_tokens([{"role": "user", "content": "a" * 300}], 500)
    assert limiter.acquire(est_small) == 0.0

    # Giant prompt (30,000 chars -> 10,000 + 2,000 raw > 4,500 effective limit) gets capped at 4500.
    huge_est = limiter.estimate_tokens([{"role": "user", "content": "x" * 30000}], 2000)
    assert huge_est == 4500

    fake.now = 5.0
    waited = limiter.acquire(huge_est)
    assert waited == pytest.approx(55.25)
    assert limiter.current_usage() == 4500


def test_zero_tpm_budget_bypasses_waiting_completely():
    fake = FakeClock(initial=0.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=0,
        window_seconds=60.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    assert limiter.acquire(999999) == 0.0
    assert limiter.acquire(999999) == 0.0
    assert fake.sleeps == []
    assert limiter.current_usage() == 0


def test_groq_provider_wires_limiter_acquire_and_reconcile():
    import json
    from pydantic import BaseModel

    class Tiny(BaseModel):
        value: str

    fake = FakeClock(initial=0.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=5000,
        window_seconds=60.0,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    provider = GroqProvider.__new__(GroqProvider)
    provider.model = "openai/gpt-oss-20b"
    provider.max_attempts = 2
    provider.rate_limit_wait = 10
    provider.max_rate_limit_retries = 6
    provider.tpm_budget = 5000
    provider.tpm_window_seconds = 60.0
    provider.tpm_limiter = limiter
    provider.client = MagicMock()
    provider.client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=json.dumps({"value": "ok"}), refusal=None),
            )
        ],
        usage=SimpleNamespace(prompt_tokens=900, completion_tokens=300),
    )

    res = provider.generate_structured("Hello", Tiny, max_completion_tokens=2000)
    assert res.value == "ok"
    # Pre-call estimate was ~2001, reconciled to exact 900 + 300 = 1200 tokens.
    assert limiter.current_usage() == 1200


def test_90_percent_soft_limit_threshold_pauses_until_recovery():
    fake = FakeClock(initial=10.0)
    limiter = SlidingWindowTPMLimiter(
        tpm_budget=8000,
        window_seconds=60.0,
        soft_limit_ratio=0.90,
        clock=fake.clock,
        sleeper=fake.sleep,
    )

    assert limiter.acquire(6000) == 0.0
    fake.now = 20.0
    # 6000 + 1500 = 7500 > 7200 (90% of 8000) -> must wait until 10.0 + 60.0 + 0.25 = 70.25.
    waited = limiter.acquire(1500)
    assert waited == pytest.approx(50.25)
    assert limiter.current_usage() == 1500
