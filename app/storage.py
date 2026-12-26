"""Games and puzzles on disk. A game is a folder with an append-only event log, a puzzle is a
folder with its details and photos."""

import json
import logging
import os
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.game import Event

log = logging.getLogger("puzlaro")

FORMAT = 1
GAME_ID = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}(-\d+)?$")
PUZZLE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class GameFolder:
    def __init__(self, path: Path):
        self.path = path
        self.id = path.name
        self._events = path / "events.jsonl"

    def append(self, event: Event, **details) -> None:
        """Write the event to disk before anyone hears that it was accepted."""
        record = {
            "type": event.type,
            "id": event.id,
            "device": event.device,
            "at": event.at,
            "received": event.received,
            **details,
        }
        line = json.dumps(record, ensure_ascii=False).encode() + b"\n"
        with self._events.open("ab+") as file:
            if file.tell() > 0:
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":
                    # Power was lost in the middle of a write. Keep the torn line, start a new one.
                    line = b"\n" + line
            file.write(line)
            file.flush()
            os.fsync(file.fileno())

    def write_photo(self, name: str, photo: Path) -> None:
        """Move a finished upload to its place. The file appears whole or not at all."""
        photo.replace(self.photos / name)

    @property
    def photos(self) -> Path:
        return self.path / "photos"

    def records(self) -> Iterator[tuple[Event, dict]]:
        """Events in the order of the log, each with all the details written there."""
        if not self._events.exists():
            return
        for number, line in enumerate(self._events.read_bytes().split(b"\n"), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                event = Event(
                    str(record["type"]),
                    str(record["id"]),
                    str(record["device"]),
                    int(record["at"]),
                    int(record["received"]),
                )
            except (ValueError, KeyError, TypeError):
                log.warning("Skipping damaged line %d in %s", number, self._events)
                continue
            yield event, record


class PuzzleFolder:
    def __init__(self, path: Path):
        self.path = path
        self.id = path.name
        self.box = path / "box.jpg"

    def read(self) -> dict | None:
        try:
            details = json.loads((self.path / "puzzle.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            details = None
        if not isinstance(details, dict):
            log.warning("Skipping a damaged puzzle %s", self.id)
            return None
        return details

    def write(self, details: dict) -> None:
        """The new version replaces the old one whole, also when power is lost."""
        self.path.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"format": FORMAT, **details}, ensure_ascii=False, indent=2) + "\n"
        new = self.path / ".puzzle.json.part"
        with new.open("w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        new.replace(self.path / "puzzle.json")

    @property
    def box_version(self) -> int | None:
        """Changes with every new photo of the box. None if there is none."""
        try:
            return self.box.stat().st_mtime_ns // 1_000_000
        except OSError:
            return None


class Storage:
    def __init__(self, data: Path):
        self.games = data / "games"
        self.puzzles = data / "puzzles"

    def create(self, now: int, utc_offset_minutes: int) -> GameFolder:
        """New game folder, named in the local time of the device that starts the game."""
        moment = datetime.fromtimestamp(now / 1000, UTC) + timedelta(minutes=utc_offset_minutes)
        base = moment.strftime("%Y-%m-%d_%H%M")
        self.games.mkdir(parents=True, exist_ok=True)
        number = 1
        while True:
            path = self.games / (base if number == 1 else f"{base}-{number}")
            try:
                path.mkdir()
                break
            except FileExistsError:
                number += 1
        info = {"format": FORMAT, "utc_offset_minutes": utc_offset_minutes}
        (path / "game.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        return GameFolder(path)

    def open(self, game_id: str) -> GameFolder | None:
        if not GAME_ID.match(game_id):
            return None
        path = self.games / game_id
        return GameFolder(path) if path.is_dir() else None

    def all(self) -> list[GameFolder]:
        if not self.games.is_dir():
            return []
        return [GameFolder(p) for p in self.games.iterdir() if p.is_dir() and GAME_ID.match(p.name)]

    def puzzle(self, puzzle_id: str) -> PuzzleFolder:
        if not PUZZLE_ID.match(puzzle_id):
            raise ValueError("bad identifier")
        return PuzzleFolder(self.puzzles / puzzle_id)

    def all_puzzles(self) -> list[PuzzleFolder]:
        if not self.puzzles.is_dir():
            return []
        return [
            PuzzleFolder(p) for p in self.puzzles.iterdir() if p.is_dir() and PUZZLE_ID.match(p.name)
        ]

    def remove_puzzle(self, folder: PuzzleFolder) -> None:
        """Nothing is deleted for good: the folder is only moved aside."""
        aside = self.puzzles / ".removed"
        aside.mkdir(exist_ok=True)
        folder.path.replace(aside / f"{folder.id}_{uuid.uuid4().hex[:8]}")
