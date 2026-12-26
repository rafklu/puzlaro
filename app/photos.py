"""Photos of the table: when to take them and how to name them.

Knows nothing about the network, files or the clock, like `app/game.py`.
"""

from dataclasses import dataclass

AFTER_CLICK = 1500  # the hand must leave the frame
WHEN_IDLE = 20_000


class PhotoPlan:
    """Decides when the cameras should take a photo."""

    def __init__(self):
        self._after_click: int | None = None
        self._last: int | None = None

    def clicked(self, now: int) -> None:
        """Clicks that fall within the waiting time share one photo."""
        if self._after_click is None:
            self._after_click = now + AFTER_CLICK

    def due(self, now: int) -> str | None:
        """Reason to take a photo right now, or None. Ask only while the game is on.

        A click just before a pause waits for its photo until the game goes on.
        """
        if self._after_click is not None and now >= self._after_click:
            reason = "click"
        elif self._last is None or now - self._last >= WHEN_IDLE:
            reason = "idle"
        else:
            return None
        if reason == "click":
            self._after_click = None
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
