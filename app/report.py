"""Says whether a game has enough data for the analysis.

    python -m app.report                      the last game with photos
    python -m app.report 2026-12-26_1930      this one
"""

import os
import sys
from collections.abc import Iterable
from pathlib import Path

from app.storage import GameFolder, Storage
from app.texts import text

ENOUGH_PHOTOS = 0.95
ENOUGH_MARKERS = 0.9
MARKERS = 4


def summary(records: Iterable[dict]) -> dict:
    """What the log of a game says about its photos.

    asked, taken  how many moments the cameras were asked for, and how many have a photo
    seen          moments with a photo that shows all four markers
    gap_ms        the longest time without a photo while the game was on
    """
    asked, taken, seen, moments, pieces = {}, set(), set(), [], 0
    stopped, last, gap = False, None, 0
    for record in records:
        kind = record["type"]
        if kind == "take_photo":
            asked[record["number"]] = record["at"]
        elif kind == "photo":
            taken.add(record["number"])
            if len(record.get("markers") or {}) == MARKERS:
                seen.add(record["number"])
        elif kind == "click":
            pieces += 1
        elif kind == "undo":
            pieces = max(0, pieces - 1)
        if kind in ("start", "resume", "pause", "idle", "finish", "take_photo"):
            moments.append((record["at"], kind, record.get("number")))
    for at, kind, number in sorted(moments, key=lambda moment: moment[0]):
        if kind in ("start", "resume"):
            stopped, last = False, at
        elif kind == "take_photo" and number not in taken:
            continue
        else:
            if last is not None and not stopped:
                gap = max(gap, at - last)
            stopped = stopped or kind != "take_photo"
            last = at
    return {"pieces": pieces, "asked": len(asked), "taken": len(taken), "seen": len(seen), "gap_ms": gap}


def verdict(found: dict) -> str:
    if not found["taken"]:
        return "report.noPhotos"
    if found["taken"] < ENOUGH_PHOTOS * found["asked"]:
        return "report.fewPhotos"
    if found["seen"] < ENOUGH_MARKERS * found["taken"]:
        return "report.fewMarkers"
    return "report.good"


def _records(folder: GameFolder) -> list[dict]:
    return [record for _, record in folder.records()]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    storage = Storage(Path(os.environ.get("DATA_DIR", "data")))
    if len(sys.argv) > 1:
        folder = storage.open(sys.argv[1])
        chosen = (folder, _records(folder)) if folder else None
    else:
        games = [(folder, _records(folder)) for folder in storage.all()]
        with_photos = [game for game in games if any(record["type"] == "photo" for record in game[1])]
        chosen = max(with_photos, key=lambda game: game[1][0]["at"], default=None)
    if chosen is None:
        raise SystemExit(text("report.noGame"))
    folder, records = chosen
    found = summary(records)
    print(text("report.game", game=folder.id, pieces=str(found["pieces"])))
    print(text("report.photos", taken=str(found["taken"]), asked=str(found["asked"])))
    print(text("report.markers", seen=str(found["seen"]), taken=str(found["taken"])))
    print(text("report.gap", seconds=str(round(found["gap_ms"] / 1000))))
    print(text(verdict(found)))


if __name__ == "__main__":
    main()
