"""A small in-memory request limiter. It assumes the app runs as a single process."""
from __future__ import annotations

import time
from collections import Counter


class RateLimiter:
    """Fixed windows. limits = {kind: (per visitor, everyone together)}"""

    def __init__(self, limits: dict[str, tuple[int, int]], window_seconds: int = 60, clock=time.monotonic):
        self.limits, self.window_seconds, self.clock = limits, window_seconds, clock
        self.window, self.counts = -1, Counter()

    def allow(self, visitor: str, kind: str) -> bool:
        window = int(self.clock() // self.window_seconds)
        if window != self.window:
            self.window, self.counts = window, Counter()
        per_visitor, total = self.limits[kind]
        if self.counts[kind, visitor] >= per_visitor or self.counts[kind, None] >= total:
            return False
        self.counts[kind, visitor] += 1
        self.counts[kind, None] += 1
        return True
