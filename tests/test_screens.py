"""Every screen in every state, compared with the table in docs/SPEC.md."""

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
}
BEFORE = {"before": True, "cameras": 1}
STATES = {
    "no game": {"view": None},
    "ended game": {"status": "finished"},
    "waiting game": {"status": "idle"},
    "before the start": {**BEFORE, "view": None},
    "before the start, ended game": {**BEFORE, "status": "finished"},
    "before the start, waiting game": {**BEFORE, "status": "idle"},
    "before the start, no connection": {**BEFORE, "view": None, "connected": False},
    "game": {},
    "camera missing": {"lost": True},
    "no connection": {"connected": False},
    "pause": {"paused": True},
    "pause, no connection": {"paused": True, "connected": False},
}
PLAYING = {"game", "camera missing", "no connection"}
WAITING = {name for name in STATES if name.startswith("before")}
EXPECTED = {
    "choice of roles": {"no game", "ended game", "waiting game"} | PLAYING,
    **dict.fromkeys(
        ["counts pieces", "only photos", "display"],
        WAITING | PLAYING | {"pause", "pause, no connection"},
    ),
}
# Names of texts and pictures in the middle.
CONTENTS = {
    "timer": "timer",
    "count": "piece count",
    "code": "QR code",
    "no-connection": "no connection",
    "last": "last result",
    "waiting": "waiting for the start",
}

# The pieces of one screen: (screens, name, given, state) => pieces.
PIECES = """(screens, name, given, state) => {
    const nothing = () => {};
    const view = 'view' in state ? null : {
        game: 'g', status: state.status ?? 'open', paused: state.paused ?? false, count: 5, mine: 5,
        piece_ms: 21000, total_ms: 900000, photos: 3, stats: null,
        camera: { working: 1, lost: state.lost ?? false },
    };
    return screens[name]({
        view, before: state.before ?? false, cameras: state.cameras ?? 0,
        connected: state.connected ?? true, mode: 'time', waiting: 0, sure: false, keys: false,
        invitation: { url: 'https://10.0.0.1:8080', code: '/code.svg', editable: false },
        camera: { working: true, problem: null }, starting: false, ...given,
        ...Object.fromEntries(['Play', 'Return', 'Probe', 'Piece', 'Undo', 'Pause', 'Role', 'Finish',
            'Retry', 'Address', 'Mode'].map(action => [`on${action}`, nothing])),
    });
}"""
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
    if piece["id"] == "cameras":
        return "ready cameras"
    kind = "" if piece["button"] else "hole " if piece["tone"] == "hole" else "text "
    return f'{kind}"{piece["label"]}"'


def middle(piece, screen):
    found = [CONTENTS[item] for item in piece["contents"] if item in CONTENTS]
    if screen == "choice of roles" or piece["label"] == "Układamy":
        return [f'"{piece["label"]}"', *[item for item in found if item != "piece count"]]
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
        places = {piece["place"]: piece for piece in pieces}
        assert len(places) == len(pieces), "two pieces in one place"
        shown = [corner(places.get(place)) for place in PLACES if place != "big"]
        expected = [cell for i, cell in enumerate(cells) if i != 2]
        assert shown == expected, function
        assert sorted(middle(places["big"], screen)) == sorted(cells[2].split(", ")), function


def test_table_has_every_state():
    rows = {}
    for screen, state, _ in (row.values for row in table()):
        rows.setdefault(screen, set()).add(state)
    assert rows == EXPECTED


def test_roles_differ_only_in_the_background_and_the_note(page):
    """A camera that counts and a remote show the same things, whatever happens."""
    for state in STATES.values():
        if state.get("status") or ("view" in state and "before" not in state):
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
            assert f'"{label}"' in texts, label
