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

log = logging.getLogger("puzlaro")

ROLES = {"remote", "camera", "display"}
SOUNDS = 6
MAX_CONNECTIONS = 50
MAX_WAITING = 200
SILENCE_LIMIT = 30_000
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
    def __init__(self, brain: Brain, clock: Callable[[], int]):
        self.brain = brain
        self.clock = clock
        self.connections: list[Connection] = []
        self._sounds: dict[str, int] = {}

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
        if self.brain.tick(now):
            self._broadcast(now)

    def _hello(self, connection: Connection, message: dict, now: int) -> None:
        device = _id(message["device"])
        connection.roles = ROLES.intersection(message.get("roles", []))
        connection.device = device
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
                "state": self._state(connection, now),
            }
        )

    def _start(self, connection: Connection, message: dict, now: int) -> None:
        id = _id(message["id"])
        offset = _int(message.get("utc_offset", 0), -14 * 60, 14 * 60)
        self.brain.start(id, connection.device, now, offset)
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
                "state": self._state(connection, now),
            }
        )

    def _broadcast(self, now: int, skip: Connection | None = None) -> None:
        for connection in self.connections:
            if connection is not skip and connection.device:
                connection.send(
                    {"type": "state", "now": now, "state": self._state(connection, now)}
                )

    def _state(self, connection: Connection, now: int) -> dict | None:
        state = self.brain.state(now)
        if state:
            state["mine"] = self.brain.current.game.count_of(connection.device)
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
