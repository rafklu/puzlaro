"""Keeps the current game: records events, then applies them.

One game is current at a time. Events that arrive late for an earlier game are
still recorded in that game's log.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.game import Event, Game, Outcome
from app.photos import Album, Request
from app.shelf import Session
from app.storage import GameFolder, Storage

log = logging.getLogger("puzlaro")

BRAIN = "brain"
ACTIONS = {"click", "undo", "pause", "resume", "finish"}


@dataclass
class Record:
    game: Game
    folder: GameFolder
    album: Album = field(default_factory=Album)
    puzzle: str | None = None
    results: list[str] = field(default_factory=list)  # photos taken after the game
    last_heard: int = 0  # when the newest entry of the log arrived
    discarded: bool = False  # started by mistake: it counts nowhere, but its log and photos stay

    def add(self, event: Event, **details) -> Outcome:
        if self.game.seen(event.id):
            return Outcome.DUPLICATE
        self.folder.append(event, **details)
        self.puzzle = _puzzle(event, details, self.puzzle)
        self._remember_result(event, details)
        self.discarded |= event.type == "discard"
        self.last_heard = max(self.last_heard, event.received)
        return self.game.apply(event)

    def _remember_result(self, event: Event, details: dict) -> None:
        if event.type == "result" and isinstance(details.get("file"), str):
            self.results.append(details["file"])

    @property
    def result(self) -> str | None:
        """The newest photo of what we made. Earlier ones stay on the disk."""
        return self.results[-1] if self.results else None

    def session(self, now: int) -> Session:
        state = self.game.state(now)
        return Session(
            self.game.id,
            self.game.started_at,
            state["status"],
            state["count"],
            state["total_ms"],
            self.result,
        )


def _puzzle(event: Event, details: dict, before: str | None) -> str | None:
    """A game gets its puzzle at the start or later. The last entry in the log is valid."""
    if event.type not in ("start", "puzzle") or "puzzle" not in details:
        return before
    puzzle = details["puzzle"]
    return puzzle if isinstance(puzzle, str) else None


def _load(folder: GameFolder) -> Record | None:
    record = Record(Game(folder.id), folder)
    for event, details in folder.records():
        record.game.apply(event)
        record.puzzle = _puzzle(event, details, record.puzzle)
        record._remember_result(event, details)
        record.discarded |= event.type == "discard"
        record.last_heard = max(record.last_heard, event.received)
        try:
            record.album.restore(details)
        except (KeyError, TypeError):
            log.warning("Skipping a damaged photo entry in %s", folder.id)
    return None if record.game.status == "new" else record


class UnknownPhoto(Exception):
    """Nobody asked for this photo."""


class Brain:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.current: Record | None = None
        self._earlier: dict[str, Record] = {}
        self._chosen: str | None = None
        self._decided = False  # somebody chose the next puzzle, or decided that there is none
        self.to_continue: Callable[[], str | None] = lambda: None  # the shelf knows that
        records = [record for folder in storage.all() if (record := _load(folder))]
        # All the pieces ever placed here. It decides about the shape of the jigsaw on the screens, so
        # neither a new game nor a forgotten one changes it.
        self.pieces = sum(record.game.count for record in records)
        if records:
            self.current = max(records, key=lambda record: record.game.started_at)
        # Games that are not in memory do not change: puzzle and summary by the name of the game.
        self._played = {
            record.game.id: (record.puzzle, record.session(record.last_heard))
            for record in records
            if record is not self.current and not record.discarded
        }

    @property
    def next_puzzle(self) -> str | None:
        """The puzzle of the game that will start next. Unless somebody has decided otherwise, it
        is the one from the last game, when it is not finished yet."""
        return self._chosen if self._decided else self.to_continue()

    @next_puzzle.setter
    def next_puzzle(self, puzzle: str | None) -> None:
        self._chosen, self._decided = puzzle, True

    def start(self, id: str, device: str, now: int, utc_offset_minutes: int = 0) -> bool:
        """Start a game. Returns False if one is already open: the device joins it."""
        next_puzzle = self.next_puzzle  # before this game becomes the last one
        if self.current:
            game = self.current.game
            if game.seen(id) or game.status == "open":
                return False
            if game.status == "idle":
                self._add_own("finish", now, reason="replaced")
            self._earlier[game.id] = self.current
        folder = self.storage.create(now, utc_offset_minutes)
        self.current = Record(Game(folder.id), folder)
        chosen = {"puzzle": next_puzzle} if next_puzzle else {}
        self._chosen, self._decided = None, False
        self.current.add(Event("start", id, device, now, now), **chosen)
        return True

    def assign(self, game_id: str, puzzle: str | None, id: str, device: str, now: int) -> bool:
        """Say which puzzle a game was about. Returns False when there is no such game."""
        record = self._find(game_id)
        if record is None:
            return False
        record.add(Event("puzzle", id, device, now, now), puzzle=puzzle)
        return True

    def discard(self, game_id: str, now: int) -> None:
        """Forget a game that has ended or waits. Only a new entry in its log says so."""
        record = self._find(game_id)
        if record is None or record.discarded or record.game.status == "open":
            return
        if record.game.status == "idle":
            record.add(Event("finish", uuid.uuid4().hex, BRAIN, now, now), reason="discarded")
        record.add(Event("discard", uuid.uuid4().hex, BRAIN, now, now))

    def sessions(self, now: int) -> dict[str, list[Session]]:
        """All the games of every puzzle."""
        in_memory = [*self._earlier.values(), *([self.current] if self.current else [])]
        games = self._played | {
            r.game.id: (None if r.discarded else r.puzzle, r.session(now)) for r in in_memory
        }
        found: dict[str, list[Session]] = {}
        for puzzle, session in games.values():
            if puzzle:
                found.setdefault(puzzle, []).append(session)
        return found

    def knows(self, id: str) -> bool:
        records = [self.current, *self._earlier.values()] if self.current else []
        return any(record.game.seen(id) for record in records)

    def act(self, game_id: str, type: str, id: str, device: str, at: int, now: int) -> Outcome:
        """Carry out a player's action. `at` is the device's time, already corrected."""
        record = self._find(game_id)
        if record is None or type not in ACTIONS:
            return Outcome.IGNORED
        at = max(record.game.started_at, min(at, now))
        before = record.game.count
        outcome = record.add(Event(type, id, device, at, now))
        self.pieces += record.game.count - before
        return outcome

    def request_photo(self, reason: str, now: int) -> Request:
        """Give the next photo its number. The log then shows also photos that never came."""
        record = self.current
        request = record.album.next_request(record.game.count, reason)
        self._add_own(
            "take_photo", now, number=request.number, count=request.count, reason=reason
        )
        record.album.add_request(request)
        return request

    def photo_folder(self, game_id: str, number: int, device: str) -> Path | None:
        """Where to upload a photo, or None if the same one is already there."""
        record = self._find(game_id)
        if record is None or record.album.request(number) is None:
            raise UnknownPhoto
        return None if record.album.has(number, device) else record.folder.photos

    def add_photo(
        self, game_id: str, number: int, id: str, device: str, at: int, now: int, upload: Path, **size
    ) -> None:
        """Keep an uploaded photo: first the file, then its entry in the log."""
        record = self._find(game_id)
        album = record.album
        if album.has(number, device):
            upload.unlink(missing_ok=True)
            return
        request = album.request(number)
        name = album.file_name(request, device)
        record.folder.write_photo(name, upload)
        at = max(record.game.started_at, min(at, now))
        record.add(
            Event("photo", id, device, at, now),
            number=number,
            count=request.count,
            reason=request.reason,
            camera=album.camera(device),
            file=name,
            **size,
        )
        album.add_photo(number, device)

    def result_folder(self, game_id: str, id: str) -> Path | None:
        """Where to upload a photo of what we made, or None if the same one is already there."""
        record = self._find(game_id)
        if record is None:
            raise UnknownPhoto
        return None if record.game.seen(id) else record.folder.photos

    def add_result(self, game_id: str, id: str, device: str, at: int, now: int, upload: Path, **size) -> None:
        """As `add_photo`, but nobody asked for it, and it may come long after the game."""
        record = self._find(game_id)
        if record.game.seen(id):
            return
        name = f"efekt-{len(record.results) + 1}.jpg"
        record.folder.write_photo(name, upload)
        at = max(record.game.started_at, min(at, now))
        record.add(Event("result", id, device, at, now), file=name, **size)

    def result_file(self, game_id: str) -> Path | None:
        record = self._find(game_id)
        return record.folder.photos / record.result if record and record.result else None

    def tick(self, now: int) -> bool:
        """Close a forgotten game. Returns True if it has just been closed."""
        deadline = self.current.game.idle_deadline() if self.current else None
        if deadline is None or now < deadline:
            return False
        self._add_own("idle", deadline, received=now)
        return True

    def state(self, now: int) -> dict | None:
        if self.current is None or self.current.discarded:
            return None
        return {
            **self.current.game.state(now),
            "photos": self.current.album.size,
            "stats": self.current.game.stats(now),
            "puzzle": self.current.puzzle,
            "ended_at": self.current.game.ended_at,
            "result": self.current.result,
        }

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
