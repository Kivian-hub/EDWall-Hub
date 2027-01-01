"""Bound concurrent and unsuccessful sign-ins for one local server."""
from collections import Counter
from threading import Lock
from time import monotonic


class LoginLimits:
    def __init__(self, clock=monotonic):
        self._clock = clock
        self._lock = Lock()
        self._failures = []
        self._pending = Counter()

    def check(self, name, verify):
        """Return (admitted, result) without holding the lock during verification."""
        with self._lock:
            now = self._clock()
            self._failures = [(key, end) for key, end in self._failures if end > now]
            active = sum(self._pending.values())
            recent = sum(key == name for key, _ in self._failures)
            if (active >= 8 or active + len(self._failures) >= 64
                    or recent + self._pending[name] >= 8):
                return False, None
            self._pending[name] += 1
        result = None
        try:
            result = verify()
            return True, result
        finally:
            with self._lock:
                self._pending[name] -= 1
                if not self._pending[name]:
                    del self._pending[name]
                if result:
                    self._failures = [item for item in self._failures if item[0] != name]
                else:
                    self._failures.append((name, self._clock() + 60))
