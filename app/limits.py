"""How many messages one visitor may send in demo chats. Only app/web.py uses this, so evals are never limited."""

import collections
import time

HOUR = 60 * 60


class VisitorLimit:
    """Remembers when each address sent its messages in the last hour.
    Kept in memory, which is enough because we run one process."""

    def __init__(self, per_hour, clock=time.monotonic):
        self._per_hour = per_hour
        self._clock = clock
        self._sent = {}  # address -> times of its messages, oldest first

    def allow(self, address):
        """True if this address may send one more message now. A refused message is not counted."""
        now = self._clock()
        for key, times in list(self._sent.items()):
            while times and now - times[0] >= HOUR:
                times.popleft()
            if not times:
                del self._sent[key]  # forget quiet visitors, so the memory does not grow forever
        times = self._sent.setdefault(address, collections.deque())
        if len(times) >= self._per_hour:
            return False
        times.append(now)
        return True
