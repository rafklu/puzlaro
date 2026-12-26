"""Game rules. Knows nothing about the network, files or the clock.

The state is the result of applying events one by one, in the order in which
the brain recorded them. Times are milliseconds since the epoch. An event may
arrive late: `at` is when it happened, `received` is when it reached the brain.
"""

from dataclasses import dataclass
from enum import Enum

IDLE_LIMIT = 30 * 60 * 1000
RECENT = 10 * 60 * 1000


@dataclass(frozen=True)
class Event:
    type: str
    id: str
    device: str
    at: int
    received: int


class Outcome(Enum):
    DONE = "done"
    DUPLICATE = "duplicate"
    IGNORED = "ignored"


@dataclass
class _Click:
    device: str
    at: int


class Game:
    def __init__(self, id: str):
        self.id = id
        self.status = "new"  # new, open, idle, finished
        self.paused = False
        self._seen: set[str] = set()
        self._clicks: list[_Click] = []
        self._anyone_clicked = False
        self.started_at = 0
        self._finished_at = 0
        self._last_activity = 0  # click, start or resume: restarts the idle countdown
        self._last_change = 0  # newest event that a late pause must not override
        self._breaks: list[tuple[int, int]] = []
        self._stopped_since: int | None = None

    @property
    def ended_at(self) -> int | None:
        """When the game ended, or stopped by itself. None while it is on."""
        return {"finished": self._finished_at, "idle": self._last_activity}.get(self.status)

    @property
    def count(self) -> int:
        return len(self._clicks)

    def count_of(self, device: str) -> int:
        """How many clicks this device can still undo."""
        return sum(click.device == device for click in self._clicks)

    def seen(self, event_id: str) -> bool:
        return event_id in self._seen

    def apply(self, event: Event) -> Outcome:
        if event.id in self._seen:
            return Outcome.DUPLICATE
        self._seen.add(event.id)
        handler = {
            "start": self._start,
            "click": self._click,
            "undo": self._undo,
            "pause": self._pause,
            "resume": self._resume,
            "idle": self._idle,
            "finish": self._finish,
        }.get(event.type)
        if handler is None or (self.status == "new" and event.type != "start"):
            return Outcome.IGNORED
        if self.status == "finished" and event.at > self._finished_at:
            return Outcome.IGNORED
        return Outcome.DONE if handler(event) else Outcome.IGNORED

    def state(self, now: int) -> dict:
        since = max((click.at for click in self._clicks), default=self.started_at)
        return {
            "game": self.id,
            "status": self.status,
            "paused": self.paused,
            "count": self.count,
            "piece_ms": max(0, self._played(now) - self._played(since)),
            "total_ms": self._played(now),
        }

    def stats(self, now: int) -> dict | None:
        """Pace of the whole team, in play time. None until there is something to compare."""
        if self.count < 2:
            return None
        moments = sorted(self._played(click.at) for click in self._clicks)
        gaps = [b - a for a, b in zip([0, *moments], moments, strict=False)]
        played = self._played(now)
        return {
            "average_ms": round(moments[-1] / len(moments)),
            "fastest_ms": min(gaps[1:]),
            "longest_ms": max(gaps),
            "recent": sum(moment > played - RECENT for moment in moments),
        }

    def idle_deadline(self) -> int | None:
        """When the game should close if nobody clicks. None if it should not."""
        if self.status != "open" or not self._anyone_clicked:
            return None
        return self._last_activity + IDLE_LIMIT

    def _played(self, moment: int) -> int:
        """Play time from the start to `moment`, without breaks."""
        breaks = list(self._breaks)
        if self._stopped_since is not None:
            breaks.append((self._stopped_since, moment))
        stopped = sum(max(0, min(end, moment) - start) for start, end in breaks if start < moment)
        return max(0, moment - self.started_at - stopped)

    def _stop(self, at: int) -> None:
        if self._stopped_since is None:
            self._stopped_since = at

    def _go(self, at: int) -> None:
        if self._stopped_since is not None:
            self._breaks.append((self._stopped_since, max(at, self._stopped_since)))
            self._stopped_since = None

    def _touch(self, at: int) -> None:
        self._last_activity = max(self._last_activity, at)
        self._last_change = max(self._last_change, at)

    def _start(self, event: Event) -> bool:
        if self.status != "new":
            return False
        self.status = "open"
        self.started_at = event.at
        self._touch(event.at)
        return True

    def _click(self, event: Event) -> bool:
        self._clicks.append(_Click(event.device, event.at))
        self._anyone_clicked = True
        if self.status == "idle" and not self.paused:
            if event.at - self._last_activity <= IDLE_LIMIT:
                # A late click proves that the game was not idle after all.
                self._stopped_since = None
            else:
                self._go(event.at)
            self.status = "open"
        self._touch(event.at)
        return True

    def _undo(self, event: Event) -> bool:
        for index in range(len(self._clicks) - 1, -1, -1):
            if self._clicks[index].device == event.device:
                del self._clicks[index]
                return True
        return False

    def _pause(self, event: Event) -> bool:
        if self.status != "open" or self.paused or event.at < self._last_change:
            return False
        self.paused = True
        self._last_change = event.at
        self._stop(event.at)
        return True

    def _resume(self, event: Event) -> bool:
        if self.status == "finished" or event.at < self._last_change:
            return False
        if self.status == "open" and not self.paused:
            return False
        self._go(event.at)
        self.status = "open"
        self.paused = False
        self._touch(event.at)
        return True

    def _idle(self, event: Event) -> bool:
        if self.status != "open":
            return False
        self.status = "idle"
        self._stop(self._last_activity)
        return True

    def _finish(self, event: Event) -> bool:
        if self.status == "finished" or event.at < self._last_change:
            return False
        self._stop(event.at)
        self.status = "finished"
        self._finished_at = event.at
        return True
