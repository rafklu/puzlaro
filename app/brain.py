"""Keeps the current game: records events, then applies them.

One game is current at a time. Events that arrive late for an earlier game are
still recorded in that game's log.
"""

import uuid
from dataclasses import dataclass

from app.game import Event, Game, Outcome
from app.storage import GameFolder, Storage

BRAIN = "brain"
ACTIONS = {"click", "undo", "pause", "resume", "finish"}


@dataclass
class Record:
    game: Game
    folder: GameFolder

    def add(self, event: Event, **details) -> Outcome:
        if self.game.seen(event.id):
            return Outcome.DUPLICATE
        self.folder.append(event, **details)
        return self.game.apply(event)


def _load(folder: GameFolder) -> Record | None:
    game = Game(folder.id)
    for event in folder.events():
        game.apply(event)
    return None if game.status == "new" else Record(game, folder)


class Brain:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.current: Record | None = None
        self._earlier: dict[str, Record] = {}
        records = [record for folder in storage.all() if (record := _load(folder))]
        if records:
            self.current = max(records, key=lambda record: record.game.started_at)

    def start(self, id: str, device: str, now: int, utc_offset_minutes: int = 0) -> bool:
        """Start a game. Returns False if one is already open: the device joins it."""
        if self.current:
            game = self.current.game
            if game.seen(id) or game.status == "open":
                return False
            if game.status == "idle":
                self._add_own("finish", now, reason="replaced")
            self._earlier[game.id] = self.current
        folder = self.storage.create(now, utc_offset_minutes)
        self.current = Record(Game(folder.id), folder)
        self.current.add(Event("start", id, device, now, now))
        return True

    def knows(self, id: str) -> bool:
        records = [self.current, *self._earlier.values()] if self.current else []
        return any(record.game.seen(id) for record in records)

    def act(self, game_id: str, type: str, id: str, device: str, at: int, now: int) -> Outcome:
        """Carry out a player's action. `at` is the device's time, already corrected."""
        record = self._find(game_id)
        if record is None or type not in ACTIONS:
            return Outcome.IGNORED
        at = max(record.game.started_at, min(at, now))
        return record.add(Event(type, id, device, at, now))

    def tick(self, now: int) -> bool:
        """Close a forgotten game. Returns True if it has just been closed."""
        deadline = self.current.game.idle_deadline() if self.current else None
        if deadline is None or now < deadline:
            return False
        self._add_own("idle", deadline, received=now)
        return True

    def state(self, now: int) -> dict | None:
        return self.current.game.state(now) if self.current else None

    def _add_own(self, type: str, at: int, received: int | None = None, **details) -> None:
        event = Event(type, uuid.uuid4().hex, BRAIN, at, received or at)
        self.current.add(event, **details)

    def _find(self, game_id: str) -> Record | None:
        if self.current and self.current.game.id == game_id:
            return self.current
        if game_id not in self._earlier:
            folder = self.storage.open(game_id)
            record = _load(folder) if folder else None
            if record is None:
                return None
            self._earlier[game_id] = record
        return self._earlier[game_id]
