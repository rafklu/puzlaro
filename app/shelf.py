"""Rules of the shelf. Like `app/game.py`, it knows nothing about files, the network or the clock.

A puzzle may take many games. Nobody presses "Zaczynamy" exactly 1000 times, so it is solved when
an ended game brings the count close enough to the number of pieces, or when a person says so.
"""

from collections.abc import Iterable
from dataclasses import dataclass

ENOUGH = 0.95  # of the pieces: some clicks are always missed
LARGEST = 100_000
LONGEST_NAME = 60
LONGEST_NOTE = 500
ORDER = ["now", "todo", "done"]


@dataclass(frozen=True)
class Session:
    """One game, as far as the shelf cares."""

    game: str
    started_at: int
    status: str
    count: int
    total_ms: int
    result: str | None = None  # the photo of what we made


def progress(size: int | None, solved_at: int | None, sessions: Iterable[Session]) -> dict:
    """What the games of a puzzle add up to.

    state   "todo" (not started), "now" (in progress) or "done" (solved)
    placed  pieces placed since it was solved last
    times   how many times it was solved
    attempt games since it was solved last
    """
    placed, times, attempt, going_on = 0, 0, [], False

    def solve() -> None:
        nonlocal placed, times
        placed, times = 0, times + 1
        attempt.clear()

    marked = solved_at is None  # already taken into account
    for session in sorted(sessions, key=lambda session: session.started_at):
        if not marked and session.started_at > solved_at:
            marked = True
            if placed or not times:
                solve()
        placed += session.count
        attempt.append(session.game)
        if session.status == "open":
            going_on = True
        elif session.status == "finished" and size and placed >= ENOUGH * size:
            solve()
    if not marked and (placed or not times) and not going_on:
        solve()
    state = "now" if placed or going_on else "done" if times else "todo"
    return {"state": state, "placed": placed, "times": times, "attempt": attempt}


def in_order(puzzles: Iterable[dict]) -> list[dict]:
    """First what we may want to reach for: in progress, then not solved, solved and given away."""
    return sorted(puzzles, key=lambda p: (p["given"], ORDER.index(p["state"]), -p["used_at"]))


def _number(value, low: int, high: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError("bad number")
    return value


def _text(value, longest: int) -> str:
    if not isinstance(value, str) or len(value) > longest:
        raise ValueError("bad text")
    return value


def _code(value) -> str | None:
    """The barcode of the box: 8 or 13 digits, or the 12 used in America. The last digit is
    calculated from the others, so a typing mistake shows at once."""
    if value is None or value == "":
        return None
    digits = _text(value, 20).replace(" ", "")
    if len(digits) == 12:
        digits = "0" + digits  # the same number in the longer notation
    if len(digits) not in (8, 13) or not (digits.isascii() and digits.isdigit()):
        raise ValueError("bad code")
    weighted = sum(int(digit) * (3 if i % 2 else 1) for i, digit in enumerate(reversed(digits)))
    if weighted % 10:
        raise ValueError("bad check digit")
    return digits


def _flag(value) -> bool:
    if not isinstance(value, bool):
        raise ValueError("bad flag")
    return value


CHECKS = {
    "name": lambda value: " ".join(_text(value, LONGEST_NAME).split()),
    "size": lambda value: _number(value, 1, LARGEST),
    "missing": lambda value: _number(value, 0, LARGEST),
    "note": lambda value: _text(value, LONGEST_NOTE).strip(),
    "ean": _code,
    "given": _flag,
    "solved_at": lambda value: _number(value, 0, 10**14),
}


def checked(details: dict) -> dict:
    """Only the fields we know. Raises ValueError when one of them makes no sense."""
    return {name: check(details[name]) for name, check in CHECKS.items() if name in details}
