"""Every screen in every state, compared with the table in docs/SPEC.md."""

import json
import re
from pathlib import Path

import pytest

SPEC = Path(__file__).parent.parent / "docs" / "SPEC.md"
PLACES = ["topLeft", "topRight", "big", "bottomLeft", "bottomRight"]

# Row of the table -> functions of app/web/screens.js that must look like it.
SCREENS = {
    "choice of roles": [("choice", {})],
    "counts pieces": [("remote", {}), ("camera", {"counts": True})],
    "only photos": [("camera", {"counts": False})],
    "display": [("display", {"mode": "time"})],
    "shelf": [("shelf", {})],
    "card of a puzzle": [("card", {})],
    "details of a puzzle": [("details", {})],
    "photo of the box": [("photo", {})],
    "what the barcode says": [("found", {})],
    "number of pieces": [("size", {})],
    "taking the result": [("shot", {})],
    "photo of the result": [("result", {})],
    "connectivity probe": [("probe", {})],
}
PUZZLE = {
    "id": "puzzle-cat", "name": "Kot na oknie", "size": 1000, "missing": 1, "note": "Od babci", "ean": "5901234123457", "given": False,
    "solved_at": None, "state": "now", "placed": 412, "times": 1, "box": 5,
    "games": [{"game": "g", "started_at": 1_798_313_400_000, "status": "finished", "count": 412, "total_ms": 6_720_000, "result": "efekt-1.jpg"}],
}  # fmt: skip
BEFORE = {"before": True, "cameras": 1, "recent": True}
STATES = {
    "no game": {"view": None},
    "puzzle chosen": {"view": None, "nextPuzzle": PUZZLE},
    "ended game": {"status": "finished"},
    "waiting game": {"status": "idle"},
    "before the start": {**BEFORE, "view": None},
    "before the start, puzzle chosen": {**BEFORE, "view": None, "nextPuzzle": PUZZLE},
    "before the start, ended game": {**BEFORE, "status": "finished"},
    "before the start, ended game with a photo": {**BEFORE, "status": "finished", "photographed": True},
    "before the start, game of another day": {**BEFORE, "status": "finished", "recent": False},
    "before the start, ended game with a puzzle": {**BEFORE, "status": "finished", "puzzle": PUZZLE},
    "before the start, puzzle just named": {**BEFORE, "status": "finished", "puzzle": PUZZLE, "assigned": "g"},
    "before the start, waiting game": {**BEFORE, "status": "idle"},
    "before the start, little space": {**BEFORE, "view": None, "lowSpace": True},
    "before the start, no connection": {**BEFORE, "view": None, "connected": False},
    "game": {},
    "camera missing": {"lost": True},
    "no connection": {"connected": False},
    "pause": {"paused": True},
    "pause, no connection": {"paused": True, "connected": False},
    "puzzles": {"view": None},
    "no puzzles": {"view": None, "puzzles": []},
    "game with this puzzle": {"puzzle": PUZZLE},
    "always": {"view": None},
    "known": {"view": None},
    "already chosen": {"view": None, "nextPuzzle": PUZZLE},
    "not started yet": {"view": None, "changes": {"state": "todo", "placed": 0, "times": 0, "games": []}},
    "no photo of the result": {"view": None, "changes": {"games": [{**PUZZLE["games"][0], "result": None}]}},
    "asked once more": {"view": None, "sure": True},
    "results": {"view": None},
    "question about sounds": {"view": None, "asking": True},
}
PLAYING = {"game", "camera missing", "no connection"}
WAITING = {name for name in STATES if name.startswith("before")}
EXPECTED = {
    "choice of roles": {"no game", "puzzle chosen", "ended game", "waiting game"} | PLAYING,
    **dict.fromkeys(
        ["counts pieces", "only photos", "display"],
        WAITING | PLAYING | {"pause", "pause, no connection"},
    ),
    "shelf": {"puzzles", "no puzzles", "no connection"},
    "card of a puzzle": {
        "no game", "not started yet", "no photo of the result", "already chosen", "game", "game with this puzzle", "no connection",
    },  # fmt: skip
    "details of a puzzle": {
        "no game", "already chosen", "game", "game with this puzzle", "no connection", "not started yet",
        "asked once more",
    },  # fmt: skip
    **dict.fromkeys(["photo of the box", "number of pieces", "taking the result"], {"always"}),
    **dict.fromkeys(["what the barcode says", "photo of the result"], {"known", "no connection"}),
    "connectivity probe": {"results", "question about sounds"},
}
# Names of texts and pictures in the middle.
CONTENTS = {
    "timer": "timer",
    "count": "piece count",
    "code": "QR code",
    "no-connection": "no connection",
    "last": "last result",
    "waiting": "waiting for the start",
    "next": "chosen puzzle",
    "cameras": "ready cameras",
    "space": "little space",
}

# The pieces of one screen: (screens, name, given, state) => pieces.
PIECES = """(screens, name, given, state) => {
    const nothing = () => {};
    const view = 'view' in state ? null : {
        game: 'g', status: state.status ?? 'open', paused: state.paused ?? false, count: 5, mine: 5,
        piece_ms: 21000, total_ms: 900000, photos: 3, stats: null,
        camera: { working: 1, lost: state.lost ?? false }, puzzle: state.puzzle ?? null,
    };
    return screens[name]({
        view, before: state.before ?? false, cameras: state.cameras ?? 0,
        connected: state.connected ?? true, mode: 'time', waiting: 0, sure: state.sure ?? false, keys: false,
        invitation: { url: 'https://10.0.0.1:8080', code: '/code.svg', editable: false },
        camera: { working: true, problem: null }, starting: false, nextPuzzle: state.nextPuzzle ?? null,
        assigned: state.assigned ?? null, recent: state.recent ?? false, photographed: state.photographed ?? false,
        lowSpace: state.lowSpace ?? false, markers: null,
        made: ONE_PUZZLE.games[0], fresh: null,
        puzzle: { ...ONE_PUZZLE, ...state.changes }, puzzles: state.puzzles ?? [ONE_PUZZLE], failed: false, busy: false,
        draft: { id: 'draft', blob: null, url: '/icon-192.png', name: ONE_PUZZLE.name, size: 1000 }, asking: state.asking ?? false,
        results: {
            websocket: { status: 'ok', detail: '166 ms' }, sse: { status: 'running', detail: '' },
            camera: { status: 'failed', detail: 'przeglądarka blokuje kamerę na tej stronie' },
            sound: { status: 'waiting', detail: '' },
        }, ...given,
        ...Object.fromEntries(['Play', 'Return', 'Probe', 'Piece', 'Undo', 'Pause', 'Role', 'Finish',
            'Retry', 'Address', 'Mode', 'Shelf', 'Which', 'Unassign', 'Back', 'Add', 'Puzzle', 'Details', 'Edit', 'Reset', 'Unchoose', 'Take',
            'Skip', 'Size', 'Accept', 'Correct', 'Result', 'Again', 'Trust', 'Camera', 'Sound', 'Heard'].map(action => [`on${action}`, nothing])),
    });
}""".replace("ONE_PUZZLE", json.dumps(PUZZLE))
DESCRIBE = f"""async ([name, given, state]) => {{
    const pieces = ({PIECES})(await import('/screens.js'), name, given, state);
    return pieces.map(({{ id, place, tone, label, press, lines = [], image }}) => ({{
        id, place, tone, label, button: Boolean(press),
        contents: [...lines.map(line => line.id), image?.id].filter(Boolean),
    }}));
}}"""


def table():
    section = SPEC.read_text(encoding="utf-8").split("### Screens and states")[1].split("\n### ")[0]
    lines = [line for line in section.splitlines() if line.startswith("|")][2:]
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return [
        pytest.param(screen, row[1], row[2:], id=f"{screen}: {row[1]}")
        for row in rows
        for screen in row[0].split(", ")
    ]


def corner(piece):
    """What a corner of the screen says, in the words of the table."""
    if piece is None:
        return "empty"
    if piece["id"] == "status":
        return "piece count"
    kind = "" if piece["button"] else "hole " if piece["tone"] == "hole" else "text "
    return f'{kind}"{piece["label"]}"'


def middle(piece, screen):
    if "question" in piece["contents"]:
        return ["question"]
    if screen in ("card of a puzzle", "details of a puzzle", "what the barcode says", "photo of the result"):
        assert piece["label"].startswith(PUZZLE["name"])
        assert piece["tone"] == "picture"
        assert piece["button"] == (screen == "card of a puzzle")
        return ["photo", "name", *(["games"] if screen == "details of a puzzle" else [])]
    if screen == "connectivity probe":
        return ["results" if len(piece["contents"]) == 4 else "question"]
    if screen in ("shelf", "photo of the box", "number of pieces", "taking the result"):
        return [f'"{piece["label"]}"']
    found = [CONTENTS[item] for item in piece["contents"] if item in CONTENTS]
    action = piece["label"].split(":")[0]  # then comes the name of the puzzle
    if screen == "choice of roles" or action == "Zaczynamy":
        return [f'"{action}"', *[item for item in found if item != "piece count"]]
    if action == "Czekamy na start" and "waiting for the start" not in found:
        found.append("waiting for the start")
    return found


@pytest.fixture(scope="module")
def page(browser, tmp_path_factory):
    from conftest import Runner

    runner = Runner(tmp_path_factory.mktemp("screens"))
    page = browser.new_page()
    page.goto(f"http://localhost:{runner()}/")
    yield page
    page.close()
    runner.stop()


@pytest.mark.parametrize(("screen", "state", "cells"), table())
def test_screen_is_as_in_the_table(page, screen, state, cells):
    for function, given in SCREENS[screen]:
        pieces = page.evaluate(DESCRIBE, [function, given, STATES[state]])
        puzzles = [piece for piece in pieces if piece["place"] == "item"]
        pieces = [piece for piece in pieces if piece["place"] != "item"]
        places = {piece["place"]: piece for piece in pieces}
        assert len(places) == len(pieces), "two pieces in one place"
        shown = [corner(places.get(place)) for place in PLACES if place != "big"]
        expected = [cell for i, cell in enumerate(cells) if i != 2]
        assert shown == expected, function
        shown = ["puzzles"] if puzzles else middle(places["big"], screen)
        assert sorted(shown) == sorted(cells[2].split(", ")), function


def test_table_has_every_state():
    rows = {}
    for screen, state, _ in (row.values for row in table()):
        rows.setdefault(screen, set()).add(state)
    assert rows == EXPECTED


def test_roles_differ_only_in_the_background_and_the_note(page):
    """A camera that counts and a remote show the same things, whatever happens."""
    for name in EXPECTED["counts pieces"]:
        state = STATES[name]
        if state.get("status"):
            continue
        remote = page.evaluate(DESCRIBE, ["remote", {}, state])
        camera = page.evaluate(DESCRIBE, ["camera", {"counts": True}, state])
        for a, b in zip(remote, camera, strict=True):
            assert [item for item in b["contents"] if item != "photos"] == a["contents"]
            if a["place"] != "big":
                assert a["tone"] == b["tone"]
            assert (a["place"], a["label"], a["button"]) == (b["place"], b["label"], b["button"])


def test_labels_in_the_table_exist_in_the_interface():
    texts = (SPEC.parent.parent / "app/web/i18n/pl.json").read_text(encoding="utf-8")
    for row in table():
        for label in re.findall(r'"([^"]+)"', " ".join(row.values[2])):
            assert label.isdigit() or f'"{label}"' in texts, label


BACK = {"back", "role", "pause"}  # one step out


@pytest.mark.parametrize(("screen", "state"), [(screen, state) for screen in EXPECTED for state in EXPECTED[screen]])
def test_places_and_colours_mean_one_thing(page, screen, state):
    """The rules are in "Look" in docs/SPEC.md."""
    paused = STATES[state].get("paused", False)
    for sure in (False, True):
        for function, given in SCREENS[screen]:
            for piece in page.evaluate(DESCRIBE, [function, {"sure": sure, **given}, STATES[state]]):
                id, place, tone = piece["id"], piece["place"], piece["tone"]
                if place in ("big", "item"):
                    assert tone in ({"back", "window"} if paused else {"blue", "picture", "window"}), id
                    continue
                out = id in BACK and not (id == "pause" and paused)  # then it says "Wznów"
                assert (place == "topLeft") == out, id
                if not piece["button"]:
                    assert tone in {"none", "hole"}, id
                elif out:
                    assert tone == "back", id
                elif id in ("finish", "reset"):
                    assert (place, tone) == ("topRight", "red" if sure else "back")
                else:
                    assert tone == "yellow", id
