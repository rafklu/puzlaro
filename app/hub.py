"""Connected devices and the messages exchanged with them.

A device talks to the brain over a WebSocket or, as a fallback, over SSE and
POST. Both carry the same JSON messages, so nothing here depends on which.
"""

import asyncio
import logging
import re
from collections.abc import Callable

from app.brain import ACTIONS, Brain
from app.game import Outcome
from app.photos import PhotoPlan
from app.requests import RESERVE

log = logging.getLogger("puzlaro")

ROLES = {"remote", "camera", "display"}
SOUNDS = 6
MAX_CONNECTIONS = 50
MAX_WAITING = 200
SILENCE_LIMIT = 30_000
PHOTO_SIZE = 3_000_000  # from an iPhone, a laptop takes smaller ones
PHOTOS_PER_PIECE = 1.3  # with those taken when nobody presses anything
USUAL_PUZZLE = 1000
CAMERA_SILENCE = 10_000  # a camera page sends a heartbeat every 4 s
_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class TooManyConnections(Exception):
    pass


class Connection:
    def __init__(self, now: int):
        self.device: str | None = None
        self.roles: set[str] = set()
        self.sound = 0
        self.last_seen = now
        self.closed = False
        self._waiting: asyncio.Queue[dict | None] = asyncio.Queue()

    def send(self, message: dict) -> None:
        if self.closed:
            return
        if self._waiting.qsize() >= MAX_WAITING:
            self.close()
        else:
            self._waiting.put_nowait(message)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._waiting.put_nowait(None)

    async def next(self, timeout: float | None = None) -> dict | None:
        """The next message to deliver, or None when the connection is over."""
        return await asyncio.wait_for(self._waiting.get(), timeout)


def _id(value) -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise ValueError("bad identifier")
    return value


def _int(value, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        raise ValueError("bad number")
    return int(value)


class Hub:
    def __init__(
        self,
        brain: Brain,
        clock: Callable[[], int],
        describe: Callable[[str | None], dict | None] = lambda puzzle: None,
        free_space: Callable[[], int] | None = None,
    ):
        """`describe(id)` tells what the screens of the game show about a puzzle, `free_space()` how
        many bytes are left for photos."""
        self.free_space = free_space
        self.brain = brain
        self.clock = clock
        self.describe = describe
        self.connections: list[Connection] = []
        self._sounds: dict[str, int] = {}
        self._plan = PhotoPlan()
        # Cameras of the current game and when each was last heard. One that was closed or lost
        # its connection stays here, so that the remotes can warn about it.
        self._cameras: dict[str, int] = {}
        self._announced: dict | None = None

    def connect(self) -> Connection:
        if len(self.connections) >= MAX_CONNECTIONS:
            raise TooManyConnections
        connection = Connection(self.clock())
        self.connections.append(connection)
        return connection

    def disconnect(self, connection: Connection) -> None:
        connection.close()
        if connection in self.connections:
            self.connections.remove(connection)

    def receive(self, connection: Connection, message) -> None:
        """Handle one message. Malformed ones are dropped without an answer."""
        now = self.clock()
        connection.last_seen = now
        if "camera" in connection.roles:
            self._cameras[connection.device] = now
        try:
            kind = message["type"]
            if kind == "hello":
                self._hello(connection, message, now)
            elif connection.device is None:
                raise ValueError("no hello")
            elif kind == "heartbeat":
                connection.send({"type": "pong", "sent": message.get("sent"), "now": now})
            elif kind == "start":
                self._start(connection, message, now)
            elif kind in ACTIONS:
                self._act(connection, message, now)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            log.warning("Bad message from a device: %s", type(error).__name__)

    def tick(self) -> None:
        now = self.clock()
        for connection in list(self.connections):
            if now - connection.last_seen > SILENCE_LIMIT:
                self.disconnect(connection)
        if self.brain.tick(now) or self._camera_status(now) != self._announced:
            self._broadcast(now)
        self._photograph(now)

    def changed(self) -> None:
        """Something that every device shows has changed outside of the messages."""
        self._broadcast(self.clock())

    def _photograph(self, now: int) -> None:
        state = self.brain.state(now)
        cameras = [c for c in self.connections if "camera" in c.roles]
        if not cameras:
            self._plan = PhotoPlan()  # the next camera starts with a photo at once
            return
        if state is None:
            return
        reason = self._plan.due(now, stopped=state["status"] != "open" or state["paused"])
        if reason is None:
            return
        request = self.brain.request_photo(reason, now)
        for camera in cameras:
            camera.send(
                {
                    "type": "take_photo",
                    "game": state["game"],
                    "number": request.number,
                    "reason": reason,
                }
            )

    def _camera_status(self, now: int) -> dict:
        heard = [now - at <= CAMERA_SILENCE for at in self._cameras.values()]
        return {"working": sum(heard), "lost": not all(heard)}

    def _follow_camera(self, connection: Connection, message: dict, now: int) -> None:
        device = connection.device
        if "camera" in connection.roles:
            if device not in self._cameras:
                # A new camera replaces those that are gone.
                self._cameras = {
                    d: at for d, at in self._cameras.items() if now - at <= CAMERA_SILENCE
                }
            self._cameras[device] = now
        elif not message.get("camera_failed"):
            # The device chose another role. One whose camera broke down is still missed.
            self._cameras.pop(device, None)

    def _hello(self, connection: Connection, message: dict, now: int) -> None:
        device = _id(message["device"])
        connection.roles = ROLES.intersection(message.get("roles", []))
        connection.device = device
        self._follow_camera(connection, message, now)
        connection.sound = self._assign_sound(device, message.get("sound"))
        # Actions recorded just before the connection broke. The device still holds
        # them as pending and would otherwise count them twice until they are resent.
        known = [
            id
            for id in message.get("pending", [])[:1000]
            if isinstance(id, str) and self.brain.knows(id)
        ]
        connection.send(
            {
                "type": "welcome",
                "sent": message.get("sent"),
                "now": now,
                "sound": connection.sound,
                "known": known,
                **self._news(connection, now),
            }
        )

    def _start(self, connection: Connection, message: dict, now: int) -> None:
        id = _id(message["id"])
        offset = _int(message.get("utc_offset", 0), -14 * 60, 14 * 60)
        if self.brain.start(id, connection.device, now, offset):
            self._cameras = {}
            self._plan = PhotoPlan()
        self._acknowledge(connection, id, Outcome.DONE, now)
        self._broadcast(now, skip=connection)

    def _act(self, connection: Connection, message: dict, now: int) -> None:
        id = _id(message["id"])
        at = _int(message.get("at", now), 0, 10**14)
        outcome = self.brain.act(
            str(message["game"]), message["type"], id, connection.device, at, now
        )
        self._acknowledge(connection, id, outcome, now)
        if outcome is Outcome.DONE:
            if message["type"] == "click":
                self._plan.clicked(now)
            elif message["type"] == "pause":
                self._plan.paused(now)
            self._broadcast(now, skip=connection)

    def _acknowledge(self, connection: Connection, id: str, outcome: Outcome, now: int) -> None:
        # The state travels in the same message, so the device never sees its own
        # action both as pending and as already counted.
        connection.send(
            {
                "type": "ack",
                "id": id,
                "outcome": outcome.value,
                "now": now,
                **self._news(connection, now),
            }
        )

    def _broadcast(self, now: int, skip: Connection | None = None) -> None:
        self._announced = self._camera_status(now)
        for connection in self.connections:
            if connection is not skip and connection.device:
                connection.send({"type": "state", "now": now, **self._news(connection, now)})

    def _news(self, connection: Connection, now: int) -> dict:
        """The game, if any, and what matters also before it starts."""
        return {
            "state": self._state(connection, now),
            "cameras": self._camera_status(now)["working"],
            "next_puzzle": self.describe(self.brain.next_puzzle),
            "low_space": self._low_space(now),
            "pieces": self.brain.pieces,
        }

    def _low_space(self, now: int) -> bool:
        """Whether the photos of the next game, or of the rest of this one, may not fit."""
        cameras = self._camera_status(now)["working"]
        if self.free_space is None or not cameras:
            return False
        current = self.brain.current
        playing = current and not current.discarded and current.game.status != "finished"
        puzzle = self.describe(current.puzzle if playing else self.brain.next_puzzle) or {}
        pieces = max(0, puzzle["size"] - puzzle["placed"]) if puzzle.get("size") else USUAL_PUZZLE
        return self.free_space() < RESERVE + pieces * PHOTOS_PER_PIECE * PHOTO_SIZE * cameras

    def _state(self, connection: Connection, now: int) -> dict | None:
        state = self.brain.state(now)
        if state:
            state["mine"] = self.brain.current.game.count_of(connection.device)
            state["camera"] = self._camera_status(now)
            state["puzzle"] = self.describe(state["puzzle"])
        return state

    def _assign_sound(self, device: str, wanted) -> int:
        """A free sound. Prefers the device's previous one, then one nobody had."""
        if device in self._sounds:
            return self._sounds[device]
        connected = {c.device for c in self.connections}
        for other in [d for d in self._sounds if d not in connected]:
            if len(self._sounds) >= SOUNDS:
                del self._sounds[other]
        taken = set(self._sounds.values())
        if isinstance(wanted, int) and 0 <= wanted < MAX_CONNECTIONS and wanted not in taken:
            sound = wanted
        else:
            sound = next(n for n in range(len(taken) + 1) if n not in taken)
        self._sounds[device] = sound
        return sound
