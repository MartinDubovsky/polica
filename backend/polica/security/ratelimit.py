"""Small in-memory rate limiter (single-process deployment)."""

import threading
import time
from collections import deque

MAX_KEYS = 50_000


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window = window_seconds
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float] | None:
        """The recent events of a key; a key without any is forgotten."""
        events = self._events.get(key)
        if events is None:
            return None
        while events and events[0] <= now - self.window:
            events.popleft()
        if not events:
            del self._events[key]
            return None
        return events

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic()) or ()) >= self.max_events

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            if self._prune(key, now) is None:
                if len(self._events) >= MAX_KEYS:
                    for other in list(self._events):
                        self._prune(other, now)
                while len(self._events) >= MAX_KEYS:  # an attack: forget the oldest
                    del self._events[next(iter(self._events))]
                self._events[key] = deque(maxlen=self.max_events)
            self._events[key].append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
