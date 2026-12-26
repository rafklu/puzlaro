"""The shelf in Chromium. Says nothing about real phones."""

import base64
import json
import re
import time

import pytest
from playwright.sync_api import expect
from test_app_browser import EDGES, SETTLED, count, events, finish, same_background, start, view
from test_contrast import CONTRAST

JPEG = b"\xff\xd8\xff" + b"box"  # enough for the brain, no browser can show it
DAY = 24 * 3600 * 1000


def put(tmp_path, id, name="", size=None, placed=0, **details):
    """A puzzle on the shelf, with one ended game when something was placed."""
    now = int(time.time() * 1000)
    folder = tmp_path / "puzzles" / f"puzzle-{id}"
    folder.mkdir(parents=True)
    details = {"name": name, "size": size, "added_at": now, **details}
    (folder / "puzzle.json").write_text(json.dumps(details), encoding="utf-8")
    if placed:
        games = tmp_path / "games"
        game = games / f"2026-12-01_{1000 + (len(list(games.iterdir())) if games.exists() else 0)}"
        game.mkdir(parents=True)
        log = [("start", {"puzzle": folder.name}), *[("click", {})] * placed, ("finish", {})]
        lines = [
            json.dumps({"type": type, "id": f"{id}-event-{i}", "device": "device-a", "at": at, "received": at, **more})
            for i, (type, more) in enumerate(log)
            for at in [now - DAY + i * 1000]
        ]
        (game / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def open_shelf(page):
    view(page, "join")
    page.click("#shelf")
    view(page, "shelf")


def last_events(tmp_path):
    newest = max((tmp_path / "games").glob("*/events.jsonl"), key=lambda log: log.stat().st_mtime)
    return [json.loads(line) for line in newest.read_text(encoding="utf-8").splitlines()]


def test_adding_the_first_puzzle_and_playing_it(run_server, open_device, tmp_path):
    port = run_server()
    page, other = open_device(port), open_device(port)
    other.click("#join-remote")
    open_shelf(page)
    page.click("#empty")
    view(page, "photo")
    expect(page.locator("body")).to_have_attribute("data-camera", "live")
    other.wait_for_timeout(600)
    expect(other.locator("#cameras")).to_be_hidden()  # it looks at a box, not at the table
    page.click("#big")
    view(page, "size")
    page.click("#size-500")
    view(page, "card")
    expect(page.locator("#big")).to_have_attribute("aria-label", "500 elementów, Jeszcze nieułożone")
    [box] = (tmp_path / "puzzles").glob("*/box.jpg")
    assert box.read_bytes().startswith(b"\xff\xd8\xff")
    page.wait_for_function("document.body.dataset.camera !== 'live'")

    page.click("#play")
    view(page, "join")
    for device, action in ((page, "Układam"), (other, "Zaczynamy")):  # everyone sees what it will be
        expect(device.locator("#action")).to_have_text(action)
        expect(device.locator("#next")).to_have_text("500 elementów")
        expect(device.locator(".tone-picture:not([hidden]) image").first).to_have_attribute("href", re.compile(box.parent.name))
    other.click("#big")
    view(other, "remote")
    assert events(tmp_path)[0]["puzzle"] == box.parent.name
    open_shelf(page)
    page.click(f"#puzzle-{box.parent.name}")
    expect(page.locator("#playing")).to_be_visible()


def test_puzzle_without_a_photo_and_with_another_number(run_server, open_device):
    page = open_device(run_server())
    open_shelf(page)
    page.click("#add")
    page.click("#skip")
    view(page, "size")
    page.click("#big")  # another number
    page.wait_for_selector("#form:not([hidden])")
    assert page.evaluate("document.activeElement.id") == "size"
    page.keyboard.type("1 0 2")
    page.fill("#name", "Mapa")
    page.fill("#missing", "x")
    page.click("#save")
    expect(page.locator("#problem")).to_contain_text("Liczby")
    page.fill("#missing", "3")
    page.fill("#ean", "5901234123458")
    page.click("#save")
    expect(page.locator("#problem")).to_contain_text("kod kreskowy")
    page.fill("#ean", "5901234123457")
    page.fill("#note", "Pożyczone od Ani")
    page.check("#solved")
    page.click("#save")
    view(page, "card")
    expect(page.locator("#big")).to_have_attribute("aria-label", "Mapa, 102 elementy, ułożone")
    page.click("#details")
    view(page, "details")
    for text in ("Mapa", "102 elementy", "Ułożone raz", "Brakuje 3 elementów", "Pożyczone od Ani", "Kod 5901234123457"):
        expect(page.locator("#big > text", has_text=text).first).to_be_visible()


def test_puzzle_named_after_the_game(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot na oknie", 3)
    put(tmp_path, "dog", "Pies", 30)
    page = open_device(run_server())
    start(page)
    for number in range(3):
        page.click("#big")
        count(page, ["1 element", "2 elementy", "3 elementy"][number])
    page.click("#pause")
    finish(page)
    view(page, "ready")
    page.click("#which")
    view(page, "shelf")
    page.click("#puzzle-puzzle-dog")  # by mistake
    view(page, "ready")
    expect(page.locator("#next")).to_have_text("Pies")  # not finished, so it goes on
    page.click("#unassign")
    expect(page.locator("#next")).to_be_hidden()
    page.click("#which")
    page.click("#puzzle-puzzle-cat")
    view(page, "ready")
    expect(page.locator("#about")).to_have_text("Ostatnia gra: Kot na oknie")
    assert [e["puzzle"] for e in last_events(tmp_path) if e["type"] == "puzzle"] == ["puzzle-dog", None, "puzzle-cat"]
    page.reload()
    view(page, "ready")
    expect(page.locator("#unassign")).to_be_hidden()  # it was a moment ago
    page.click("#shelf")  # the same as on the first screen
    view(page, "shelf")
    expect(page.locator("#puzzle-puzzle-cat")).to_have_attribute("aria-label", "Kot na oknie, 3 elementy, ułożone")
    expect(page.locator("#puzzle-puzzle-dog")).to_have_attribute("aria-label", "Pies, 30 elementów")


def test_unfinished_puzzle_is_chosen_by_itself(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 500, placed=12)
    page = open_device(run_server())
    view(page, "join")
    expect(page.locator("#next")).to_have_text("Kot")
    expect(page.locator("#join-remote")).to_contain_text("12 z 500, w trakcie")
    start(page)
    assert last_events(tmp_path)[0]["puzzle"] == "puzzle-cat"


def test_game_that_starts_takes_everyone_from_the_shelf(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 500)
    port = run_server()
    a, b = open_device(port), open_device(port)
    start(a)
    a.click("#big")
    b.click("#join-remote")
    a.click("#pause")
    finish(a)
    view(b, "ready")
    b.click("#shelf")
    view(b, "shelf")
    a.click("#big")
    view(a, "remote")
    view(b, "remote")
    b.wait_for_timeout(SETTLED)
    b.click("#big")  # not a leftover of the shelf
    count(a, "1 element")


@pytest.mark.parametrize("how", ["button", "gesture"])
def test_every_way_back_goes_one_screen_up(run_server, open_device, tmp_path, how):
    put(tmp_path, "cat", "Kot", 500)
    page = open_device(run_server())

    def back():
        if how == "button":
            page.click("#list-back" if page.locator("#list-back").is_visible() else "#back")
        else:
            page.go_back()

    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    view(page, "card")
    page.click("#big")
    view(page, "details")
    page.reload()
    view(page, "details")
    page.click("#edit")
    page.wait_for_selector("#form:not([hidden])")
    back()
    for name in ("details", "card", "shelf"):
        view(page, name)
        back()
    view(page, "join")

    page.click("#shelf")
    view(page, "shelf")
    page.click("#list-add")
    view(page, "photo")
    page.click("#skip")
    for name in ("size", "photo", "shelf"):
        view(page, name)
        back()
    view(page, "join")

    page.click("#join-remote")
    view(page, "ready")
    page.click("#probe")
    expect(page.locator("#trust")).to_be_visible()
    back()
    view(page, "ready")
    page.click("#role") if how == "button" else page.go_back()
    view(page, "join")
    assert page.evaluate("history.state?.depth ?? 0") == 0


@pytest.mark.parametrize("how", ["button", "gesture"])
def test_from_a_new_puzzle_back_to_the_collection(run_server, open_device, tmp_path, how):
    put(tmp_path, "cat", "Kot", 500)
    page = open_device(run_server())
    open_shelf(page)
    page.click("#list-add")
    page.click("#skip")
    page.click("#size-1000")
    view(page, "card")
    page.click("#back") if how == "button" else page.go_back()
    view(page, "shelf")  # not to the photo of a puzzle that is already there
    expect(page.locator("#gallery .cover")).to_have_count(2)
    page.click("#list-back")
    view(page, "join")


def test_saving_the_form_goes_one_screen_up(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 500)
    page = open_device(run_server())
    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    page.click("#details")
    page.click("#edit")
    page.fill("#name", "Kocur")
    page.click("#save")
    view(page, "details")
    expect(page.locator("#name")).to_have_text("Kocur")
    page.click("#play")
    view(page, "join")
    assert page.evaluate("history.state?.depth ?? 0") == 0


def test_removing_a_puzzle(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 5, placed=5)
    page = open_device(run_server())
    page.goto(page.url + "puzzle.html?id=puzzle-cat")
    page.click("#remove")
    expect(page.locator("#remove")).to_have_text("Na pewno?")
    expect(page.locator("#keeps")).to_be_visible()
    page.click("#remove")
    view(page, "shelf")
    expect(page.locator("#empty")).to_be_visible()
    assert len(list((tmp_path / "puzzles" / ".removed").iterdir())) == 1
    assert len(list((tmp_path / "games").iterdir())) == 1


def test_shelf_without_a_connection(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 500)
    port = run_server()
    page = open_device(port)
    open_shelf(page)
    page.click("#list-add")
    page.click("#skip")
    view(page, "size")
    run_server.stop()
    page.click("#size-500")
    expect(page.locator("#hint")).to_have_text("Bez połączenia, spróbuj znowu")
    run_server(port)
    page.wait_for_timeout(500)
    page.click("#size-500")  # nothing has to be done again
    view(page, "card")
    assert len(list((tmp_path / "puzzles").glob("*/puzzle.json"))) == 2


@pytest.mark.parametrize(("width", "height", "across"), [(320, 568, 1), (390, 797, 1), (768, 1024, 1), (1440, 900, 3)])
def test_collection_on_every_screen(run_server, open_device, tmp_path, width, height, across):
    put(tmp_path, "now", "Balony nad doliną", 1000, placed=12)
    put(tmp_path, "todo", "Bardzo długa nazwa układanki z planetami", 100000)
    put(tmp_path, "done", "WWWWWWWWWWWWWWWWWW", 5, placed=5)
    put(tmp_path, "given", size=1000, given=True)
    put(tmp_path, "empty")
    for i in range(9):
        put(tmp_path, f"more-{i}", f"Kolejne {i}", 500)
    page = open_device(run_server(), width, height, CONTRAST)
    page.wait_for_selector("#shelf")
    top = page.locator("#shelf .face").bounding_box()
    page.click("#shelf")
    page.wait_for_selector("#gallery .cover")
    page.evaluate("document.fonts.ready")
    scale = min(width / 360, height / 640)

    # "Dodaj" is where "Półka" was, give or take the tabs.
    add = page.locator("#list-add .face").bounding_box()
    assert abs(add["x"] + add["width"] / 2 - top["x"] - top["width"] / 2) < 30 * scale
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.evaluate("document.documentElement.scrollHeight") > height

    texts = page.evaluate(
        """() => [...document.querySelectorAll('#gallery g[role=button]')].map(piece => ({
            id: piece.id, top: piece.querySelector('.face').getBBox().y,
            texts: [...piece.querySelectorAll('text')].map(text => ({
                text: text.textContent, width: text.getComputedTextLength(),
                contrast: contrast(getComputedStyle(text).fill, getComputedStyle(piece.querySelector('.band, .face')).fill),
            })),
        }))"""
    )
    puzzles = [piece for piece in texts if piece["id"].startswith("puzzle-")]
    assert [p["id"].removeprefix("puzzle-puzzle-") for p in puzzles][0] == "now"
    assert [p["id"].removeprefix("puzzle-puzzle-") for p in puzzles][-2:] == ["done", "given"]
    assert sum(abs(piece["top"] - puzzles[0]["top"]) < 60 for piece in puzzles) == across
    for piece in texts:
        for text in piece["texts"]:
            assert text["contrast"] >= 4.5, text
            assert text["width"] < (255 if piece in puzzles else 98), text


PAINT = """async ([id, colour]) => {
    const canvas = document.createElement('canvas');
    [canvas.width, canvas.height] = [400, 300];
    const context = canvas.getContext('2d');
    context.fillStyle = colour;
    context.fillRect(0, 0, 400, 300);
    const photo = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg'));
    await fetch(`/puzzles/${id}/box`, { method: 'POST', body: photo });
}"""
LOOK = """async ([picture, x, y]) => {
    const image = new Image();
    image.src = `data:image/png;base64,${picture}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    [canvas.width, canvas.height] = [image.width, image.height];
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0);
    return [...context.getImageData(x, y, 1, 1).data].slice(0, 3);
}"""


@pytest.mark.parametrize("colour", ["#ffffff", "#ffe000", "#808080", "#000000"])
def test_details_can_be_read_on_every_photo(run_server, open_device, tmp_path, colour):
    put(tmp_path, "cat", "Kot", 500)
    page = open_device(run_server(), script=CONTRAST)
    page.evaluate(PAINT, ["puzzle-cat", colour])
    open_shelf(page)
    page.wait_for_function("document.querySelector('#puzzle-puzzle-cat image')?.getAttribute('href')")
    page.click("#puzzle-puzzle-cat")
    page.click("#details")
    view(page, "details")
    page.wait_for_timeout(400)
    box = page.locator("#big .face").bounding_box()
    place = [round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] * 0.8)]
    seen = page.evaluate(LOOK, [base64.b64encode(page.screenshot()).decode(), *place])
    assert page.evaluate("under => contrast('#fff', `rgb(${under})`)", seen) >= 4.5, seen
    if colour == "#000000":
        assert max(seen) < 120  # the photo is really there, not only the blue piece


@pytest.mark.parametrize("width", [390, 1280])
def test_shelf_changes_its_shape_only_after_a_piece(run_server, open_device, tmp_path, width):
    put(tmp_path, "cat", "Kot", 500, placed=3)
    put(tmp_path, "dog", "Pies", 500)
    port = run_server()
    reader, player = open_device(port, width), open_device(port)
    view(reader, "join")
    reader.wait_for_timeout(SETTLED)  # a new device learns the number of pieces only now
    before = reader.evaluate(EDGES)
    open_shelf(reader)
    reader.wait_for_selector("#gallery .cover")
    assert same_background(before, reader.evaluate(EDGES))
    start(player)
    assert same_background(before, reader.evaluate(EDGES))

    lines = reader.locator("#gallery .cut")
    shape = lines.get_attribute("d")
    puzzle = reader.locator("#gallery .cover").first.element_handle()
    player.click("#big")
    expect(lines).not_to_have_attribute("d", shape)
    assert puzzle.evaluate("element => element.isConnected")  # somebody may be pressing it
    player.click("#undo")
    expect(lines).to_have_attribute("d", shape)


def test_photos_below_the_screen_wait_until_somebody_scrolls(run_server, open_device, tmp_path):
    for i in range(9):
        put(tmp_path, f"cat-{i}", f"Kot {i}", 500)
        (tmp_path / "puzzles" / f"puzzle-cat-{i}" / "box.jpg").write_bytes(JPEG)
    page = open_device(run_server())
    open_shelf(page)
    page.wait_for_selector("#gallery .cover")
    loaded = "document.querySelectorAll('#gallery image[href]').length"
    assert 1 <= page.evaluate(loaded) < 9
    page.mouse.move(200, 400)
    page.mouse.wheel(0, 20000)
    page.wait_for_function(f"{loaded} === 9")


def test_forgetting_a_game_started_by_mistake(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 5, placed=5)
    port = run_server()
    page = open_device(port)
    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    page.click("#play")
    start(page)
    page.click("#big")
    count(page, "1 element")
    other = open_device(port)
    open_shelf(other)
    other.click("#puzzle-puzzle-cat")
    other.click("#details")
    expect(other.locator("#state")).to_have_text("1 z 5, w trakcie")
    expect(other.locator("#reset")).to_be_hidden()  # not while somebody plays
    page.click("#pause")
    finish(page)
    view(page, "ready")
    expect(page.locator("#big")).to_contain_text("1 z 5, w trakcie")  # waits for the next game

    other.click("#reset")
    expect(other.locator("#reset")).to_have_attribute("aria-label", "Na pewno?")
    expect(other.locator("#big")).to_contain_text("Tylko ta próba: 1 element")
    other.click("#reset")
    expect(other.locator("#times")).to_have_text("Ułożone raz")
    expect(other.locator("#state")).to_be_hidden()
    expect(page.locator("#big")).not_to_contain_text("w trakcie")  # it is not the last game any more
    expect(page.locator("#last")).to_be_hidden()
    page.click("#big")
    view(page, "remote")
    count(page, "0 elementów")

    page.click("#pause")
    finish(page)
    other.click("#reset")
    expect(other.locator("#big")).to_contain_text("Cała historia: ułożone raz")
    other.wait_for_timeout(300)
    other.click("#reset")
    expect(other.locator("#times")).to_have_text("Jeszcze nieułożone")
    expect(other.locator("#reset")).to_be_hidden()


def test_details_fit_when_there_is_a_lot_to_say(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Bardzo długa nazwa układanki z planetami", 5, placed=5, missing=2, note="Notatka " * 9,
        ean="5901234123457", given=True)  # fmt: skip
    page = open_device(run_server(), 320, 568)
    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    page.click("#details")
    view(page, "details")
    piece = page.locator("#big .face").bounding_box()
    rows = [row.bounding_box() for row in page.locator("#big > text").all()]
    assert len(rows) >= 8
    assert min(row["y"] for row in rows) > piece["y"] and max(row["y"] + row["height"] for row in rows) < piece["y"] + piece["height"]
    gaps = [b["y"] - a["y"] for a, b in zip(rows, rows[1:], strict=False)]
    assert min(gaps) >= 13  # the letters do not touch


@pytest.mark.parametrize(
    ("path", "button", "then"),
    [
        ([], "#join-remote", "ready"),  # not a game started by mistake
        ([], "#shelf", "shelf"),
        (["#join-remote", "#big", "#big"], "#pause", "remote"),  # paused, still in the same role
        (["#join-remote", "#big", "#big", "#pause"], "#finish", "remote"),  # the question is still there
        (["#join-remote", "#big", "#big", "#pause"], "#pause", "remote"),  # nothing is taken back
        (["#shelf"], "#puzzle-puzzle-cat", "card"),
        (["#shelf", "#puzzle-puzzle-cat"], "#details", "details"),
        (["#shelf", "#puzzle-puzzle-cat"], "#play", "join"),
        (["#shelf", "#puzzle-puzzle-cat", "#details"], "#reset", "details"),
        (["#shelf", "#puzzle-puzzle-cat", "#details"], "#back", "card"),
        (["#shelf", "#list-add"], "#skip", "size"),
        (["#shelf", "#list-add", "#skip"], "#size-1500", "card"),
    ],
)
def test_double_tap_is_one_tap(run_server, open_device, tmp_path, path, button, then):
    put(tmp_path, "cat", "Kot", 5, placed=2)
    page = open_device(run_server())
    for step in path:
        page.click(step)
        page.wait_for_timeout(SETTLED)
    box = page.locator(f"{button} .face").bounding_box()
    page.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, delay=30)
    page.wait_for_timeout(700)
    view(page, then)
    if button == "#finish":
        expect(page.locator("#finish")).to_have_attribute("aria-label", "Na pewno?")
    if button == "#reset":
        expect(page.locator("#question")).to_be_visible()
    if path[-1:] == ["#pause"] and button == "#pause":
        count(page, "1 element")


def test_choice_of_a_puzzle_can_be_taken_back(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 500)
    page = open_device(run_server())
    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    page.click("#play")
    view(page, "join")
    expect(page.locator("#next")).to_have_text("Kot")
    open_shelf(page)
    page.click("#puzzle-puzzle-cat")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Cofnij wybór")
    page.wait_for_timeout(SETTLED)
    page.click("#play")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Wybierz do gry")
    page.click("#back")
    page.click("#list-back")
    view(page, "join")
    expect(page.locator("#next")).to_be_hidden()
