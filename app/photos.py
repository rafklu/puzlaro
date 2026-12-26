"""Photos of the table: when to take them and how to name them.

Knows nothing about the network, files or the clock, like `app/game.py`.
"""

from dataclasses import dataclass

AFTER_CLICK = 1500  # the hand must leave the frame
WHEN_IDLE = 20_000


class PhotoPlan:
    """Decides when the cameras should take a photo."""

    def __init__(self):
        self._waiting: tuple[int, str] | None = None  # when and why, once the hand is gone
        self._last: int | None = None

    def clicked(self, now: int) -> None:
        """Clicks that fall within the waiting time share one photo."""
        if self._waiting is None:
            self._waiting = (now + AFTER_CLICK, "click")

    def paused(self, now: int) -> None:
        """A game ends from a pause, so this may be the last photo of all."""
        self._waiting = (now + AFTER_CLICK, "pause")

    def due(self, now: int, stopped: bool = False) -> str | None:
        """Reason to take a photo right now, or None. When the game is `stopped`, only what waits
        since before it."""
        if self._waiting is not None and now >= self._waiting[0]:
            reason = self._waiting[1]
            self._waiting = None
        elif stopped:
            return None
        elif self._last is None or now - self._last >= WHEN_IDLE:
            reason = "idle"
        else:
            return None
        self._last = now
        return reason


@dataclass(frozen=True)
class Request:
    number: int
    count: int
    reason: str


class Album:
    """Photo requests and photos of one game, restored from its event log."""

    def __init__(self):
        self._requests: dict[int, Request] = {}
        self._cameras: dict[str, int] = {}
        self._taken: set[tuple[int, str]] = set()

    @property
    def size(self) -> int:
        return len(self._taken)

    def restore(self, record: dict) -> None:
        if record["type"] == "take_photo":
            self.add_request(Request(record["number"], record["count"], record["reason"]))
        elif record["type"] == "photo":
            self._cameras[record["device"]] = record["camera"]
            self.add_photo(record["number"], record["device"])

    def next_request(self, count: int, reason: str) -> Request:
        return Request(max(self._requests, default=0) + 1, count, reason)

    def add_request(self, request: Request) -> None:
        self._requests[request.number] = request

    def request(self, number: int) -> Request | None:
        return self._requests.get(number)

    def camera(self, device: str) -> int:
        """Number of the camera within the game, in the order of their first photos."""
        return self._cameras.setdefault(device, max(self._cameras.values(), default=0) + 1)

    def has(self, number: int, device: str) -> bool:
        return (number, device) in self._taken

    def add_photo(self, number: int, device: str) -> None:
        self._taken.add((number, device))

    def file_name(self, request: Request, device: str) -> str:
        idle = "_cisza" if request.reason == "idle" else ""
        return f"{request.count:04}_z{request.number:04}{idle}_kamera-{self.camera(device)}.jpg"


def placed(markers: str | None) -> dict:
    """What the phone says about the markers, for the log: corner of the mat -> its four points
    (x, y, x, y...). Nothing when it did not look, or when that makes no sense: the photo counts more."""
    if markers is None:
        return {}
    found = {}
    try:
        for marker in filter(None, markers.split(";")):
            corner, *points = map(int, marker.split(","))
            if corner not in range(1, 5) or len(points) != 8:
                raise ValueError("bad marker")
            found[str(corner)] = points
    except ValueError:
        return {}
    return {"markers": found}
