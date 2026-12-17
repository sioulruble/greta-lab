import time


class Clock:
    """Seconds since the session started, shared by every event."""

    def __init__(self) -> None:
        self._start = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self._start
