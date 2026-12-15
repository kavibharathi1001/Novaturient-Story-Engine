from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import threading
import time
from typing import Any


@dataclass
class _TokenReservation:
    reservation_id: str
    timestamp: float
    tokens: int


class SlidingWindowTPMLimiter:
    """
    Thread-safe proactive sliding-window tokens-per-minute (TPM) pacer.

    Uses an injectable clock/sleeper so production waits accurately over a
    rolling 60-second window while unit tests verify exact wait math in 0ms.
    """

    def __init__(
        self,
        tpm_budget: int = 0,
        window_seconds: float = 60.0,
        soft_limit_ratio: float = 0.90,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.tpm_budget = max(0, int(tpm_budget))
        self.window_seconds = max(1.0, float(window_seconds))
        self.soft_limit_ratio = min(1.0, max(0.1, float(soft_limit_ratio)))
        self._effective_budget = (
            max(1, int(self.tpm_budget * self.soft_limit_ratio))
            if self.tpm_budget > 0
            else 0
        )
        self._clock = clock or time.monotonic
        self._sleep = sleeper or time.sleep
        self._lock = threading.Lock()
        self._entries: deque[_TokenReservation] = deque()
        self._counter = 0
        self.last_reservation_id: str | None = None

    def _purge_expired_locked(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._entries and self._entries[0].timestamp <= cutoff:
            self._entries.popleft()

    def _current_used_locked(self) -> int:
        return sum(entry.tokens for entry in self._entries)

    def current_usage(self) -> int:
        if self.tpm_budget <= 0:
            return 0
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            return self._current_used_locked()

    def estimate_tokens(
        self,
        messages: list[dict[str, Any]],
        max_completion_tokens: int,
    ) -> int:
        total_chars = sum(
            len(str(msg.get("content", "")))
            for msg in messages
        )
        raw_estimate = max(
            1,
            (total_chars // 3) + max(0, int(max_completion_tokens)),
        )
        if self._effective_budget > 0:
            return min(raw_estimate, self._effective_budget)
        return raw_estimate

    def acquire_slot(self, estimated_tokens: int) -> tuple[str | None, float]:
        if self.tpm_budget <= 0:
            return None, 0.0

        effective_estimate = min(
            max(1, int(estimated_tokens)),
            self._effective_budget,
        )
        total_waited = 0.0

        while True:
            sleep_for = 0.0
            with self._lock:
                now = self._clock()
                self._purge_expired_locked(now)
                used = self._current_used_locked()

                if used + effective_estimate <= self._effective_budget or not self._entries:
                    self._counter += 1
                    res_id = f"res_{self._counter}"
                    self._entries.append(
                        _TokenReservation(
                            reservation_id=res_id,
                            timestamp=now,
                            tokens=effective_estimate,
                        )
                    )
                    self.last_reservation_id = res_id
                    return res_id, total_waited

                oldest = self._entries[0]
                sleep_for = max(
                    0.05,
                    (oldest.timestamp + self.window_seconds) - now + 0.25,
                )
                pct = int(round(self.soft_limit_ratio * 100))
                print(
                    f"[Groq TPM pacer] {pct}% threshold reached; "
                    f"recovering for {sleep_for:.2f}s "
                    f"(used={used}, est={effective_estimate}, "
                    f"limit={self._effective_budget}, budget={self.tpm_budget})"
                )

            self._sleep(sleep_for)
            total_waited += sleep_for

    def acquire(self, estimated_tokens: int) -> float:
        _, waited = self.acquire_slot(estimated_tokens)
        return waited

    def reconcile(
        self,
        reservation_id: str | None,
        actual_tokens: int | None,
    ) -> None:
        if self.tpm_budget <= 0:
            return

        with self._lock:
            target: _TokenReservation | None = None
            if reservation_id is None:
                if self._entries:
                    target = self._entries[-1]
            else:
                for entry in self._entries:
                    if entry.reservation_id == reservation_id:
                        target = entry
                        break

            if target is None:
                return

            if actual_tokens is None or int(actual_tokens) <= 0:
                self._entries.remove(target)
                return

            target.tokens = int(actual_tokens)


_LIMITERS_LOCK = threading.Lock()
_SHARED_LIMITERS: dict[tuple[str, int, float, float], SlidingWindowTPMLimiter] = {}


def get_shared_tpm_limiter(
    model: str,
    tpm_budget: int,
    window_seconds: float = 60.0,
    soft_limit_ratio: float = 0.90,
) -> SlidingWindowTPMLimiter:
    budget = max(0, int(tpm_budget))
    ratio = min(1.0, max(0.1, float(soft_limit_ratio)))
    if budget <= 0:
        return SlidingWindowTPMLimiter(
            tpm_budget=0,
            window_seconds=window_seconds,
            soft_limit_ratio=ratio,
        )

    key = (model.strip(), budget, max(1.0, float(window_seconds)), ratio)
    with _LIMITERS_LOCK:
        limiter = _SHARED_LIMITERS.get(key)
        if limiter is None:
            limiter = SlidingWindowTPMLimiter(
                tpm_budget=budget,
                window_seconds=key[2],
                soft_limit_ratio=ratio,
            )
            _SHARED_LIMITERS[key] = limiter
        return limiter
