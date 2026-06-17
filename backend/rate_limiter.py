"""Sliding-window rate limiters for LLM providers.

Shared across answer.py and classifier.py so all calls in the process
count toward the same per-provider budget.

Limits (matching free-tier quotas):
  groq  — 30 RPM (primary key)
  groq2 — 30 RPM (fallback key)
"""

import time
import threading
from collections import deque

LIMITS = {
    "groq":  30,
    "groq2": 30,
}


class _SlidingWindowLimiter:
    def __init__(self, max_calls: int, period: float = 60.0):
        self._max = max_calls
        self._period = period
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def wait(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._calls and self._calls[0] <= now - self._period:
                    self._calls.popleft()
                if len(self._calls) < self._max:
                    self._calls.append(now)
                    return
                wait_for = self._calls[0] + self._period - now

            time.sleep(wait_for)


_limiters: dict[str, _SlidingWindowLimiter] = {
    provider: _SlidingWindowLimiter(rpm)
    for provider, rpm in LIMITS.items()
}


def acquire(provider: str) -> None:
    """Block until a call slot is available for `provider`."""
    limiter = _limiters.get(provider)
    if limiter:
        limiter.wait()
