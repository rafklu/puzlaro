"""Boxes shown to the camera, in Chromium with a drawn barcode. Says nothing about real phones."""

import base64
import json
import re

import pytest
from playwright.sync_api import expect
from test_app_browser import SETTLED, count, finish, start, view
from test_shelf_browser import last_events, open_shelf, put

from app.lookup import LimitReached

BOX = "8005125318131"
OTHER = "5900511105568"
SHOP = "https://shop.example"
WIZARD = {
    "title": "Clementoni - 1500 Piece Puzzle (WIZARD WORKSHOP)", "brand": "Clementoni",
    "category": "Toys & Games > Puzzles > Jigsaw Puzzles", "images": [f"{SHOP}/gone.jpg", f"{SHOP}/box.jpg"],
}  # fmt: skip

# A camera that sees whatever `window.showBox(code)` draws.
CAMERA = """
const L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011'];
const SIDES = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];
const R = L.map(bits => [...bits].map(bit => 1 - bit).join(''));
const G = R.map(bits => [...bits].reverse().join(''));
const table = Object.assign(document.createElement('canvas'), { width: 1080, height: 1440 });
const pen = table.getContext('2d');
window.showBox = code => {
    pen.fillStyle = '#998';
    pen.fillRect(0, 0, 1080, 1440);
    if (!code) return;
    const [first, ...rest] = [...code].map(Number);
    const left = rest.slice(0, 6).map((n, i) => (SIDES[first][i] === 'L' ? L : G)[n]).join('');
    const bits = `101${left}01010${rest.slice(6).map(n => R[n]).join('')}101`;
    pen.fillStyle = '#fff';
    pen.fillRect(290, 590, 500, 260);
    pen.fillStyle = '#000';
    [...bits].forEach((bit, i) => { if (bit === '1') pen.fillRect(350 + i * 4, 610, 4, 220); });
};
window.showBox(null);
setInterval(() => { pen.fillStyle = '#887'; pen.fillRect(0, 0, 2, 2); }, 50);  // a still picture sends no frames
navigator.mediaDevices.getUserMedia = async () => table.captureStream(20);
"""
PICTURE = """() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 480 });
    canvas.getContext('2d').fillRect(0, 0, 640, 480);
    return canvas.toDataURL('image/jpeg').split(',')[1];
}"""


@pytest.fixture
def open_phone(run_server, open_device):
    """Starts the server, so what is on the shelf has to be there before."""
    return lambda: with_a_shop(open_device(run_server(), script=CAMERA))


def with_a_shop(page):
    picture = base64.b64decode(page.evaluate(PICTURE))
    outside = []

    def shop(route):
        outside.append(route.request.url)
        found = route.request.url.endswith("/box.jpg")
        route.fulfill(
            status=200 if found else 404, body=picture if found else b"",
            headers={"Access-Control-Allow-Origin": "*", "Content-Type": "image/jpeg"},
        )  # fmt: skip

    page.route(re.compile(r"^https?://(?!localhost)"), shop)
    page.outside = outside
    return page


def show(page, code, button="#list-add"):
    """From the shelf to the camera, and a box in front of it."""
    page.click(button)
    view(page, "photo")
    expect(page.locator("#note")).to_have_text("albo pokaż kod kreskowy")
    page.evaluate("code => showBox(code)", code)


def wait_for(page, name):
    """A screen that comes by itself ignores taps for a moment."""
    view(page, name)
    page.wait_for_timeout(SETTLED)


def saved(tmp_path):
    return [json.loads(file.read_text(encoding="utf-8")) for file in (tmp_path / "puzzles").glob("*/puzzle.json")]


def test_new_box_that_the_database_knows(open_phone, database, tmp_path):
    database[BOX] = WIZARD
    put(tmp_path, "cat", "Kot", 500)
    phone = open_phone()
    open_shelf(phone)
    show(phone, BOX)
    wait_for(phone, "found")
    expect(phone.locator("#big")).to_have_attribute("aria-label", "Wizard Workshop, 1500 elementów")
    expect(phone.locator("#big image")).to_have_attribute("href", re.compile("^blob:"))
    assert phone.outside == [f"{SHOP}/gone.jpg", f"{SHOP}/box.jpg"]  # and the library comes from the app
    phone.click("#accept")
    view(phone, "card")
    expect(phone.locator("#big")).to_have_attribute("aria-label", "Wizard Workshop, 1500 elementów")
    [puzzle] = [puzzle for puzzle in saved(tmp_path) if puzzle["name"] != "Kot"]
    assert (puzzle["name"], puzzle["size"], puzzle["ean"]) == ("Wizard Workshop", 1500, BOX)
    [box] = (tmp_path / "puzzles").glob("*/box.jpg")
    assert box.read_bytes().startswith(b"\xff\xd8\xff")

    # The same box again is already on the shelf.
    phone.click("#back")
    view(phone, "shelf")
    show(phone, BOX)
    view(phone, "card")
    expect(phone.locator("#big")).to_have_attribute("aria-label", "Wizard Workshop, 1500 elementów")
    phone.click("#back")
    view(phone, "shelf")
    assert database["asked"] == [BOX]
    assert len(saved(tmp_path)) == 2


def test_wrong_answer_can_be_left_or_corrected(open_phone, database, tmp_path):
    database[BOX] = WIZARD
    phone = open_phone()
    open_shelf(phone)
    show(phone, BOX, "#empty")
    wait_for(phone, "found")
    phone.click("#back")
    view(phone, "photo")
    phone.wait_for_timeout(1500)  # the box is still in front of the camera
    view(phone, "photo")
    phone.click("#big")
    view(phone, "size")
    phone.click("#back")
    phone.evaluate("code => showBox(code)", OTHER)
    expect(phone.locator("#note")).to_have_text("Kodu nie ma w bazie")
    phone.evaluate("code => showBox(code)", BOX)
    wait_for(phone, "found")
    phone.click("#correct")
    phone.wait_for_selector("#form:not([hidden])")
    assert phone.input_value("#name") == "Wizard Workshop"
    assert phone.input_value("#size") == "1500"
    assert phone.input_value("#ean") == BOX
    assert len(saved(tmp_path)) == 1


@pytest.mark.parametrize(
    ("answer", "note"),
    [(None, "Kodu nie ma w bazie"), ({"title": "Coffee", "category": "Food"}, "Kodu nie ma w bazie"),
     (LimitReached(), "Baza kodów nie odpowiada"), (OSError(), "Baza kodów nie odpowiada")],
)  # fmt: skip
def test_photo_when_the_database_does_not_help(open_phone, database, tmp_path, answer, note):
    database[BOX] = answer
    phone = open_phone()
    open_shelf(phone)
    show(phone, BOX, "#empty")
    expect(phone.locator("#note")).to_have_text(note)
    phone.evaluate("showBox(null)")
    phone.click("#big")
    view(phone, "size")
    phone.click("#size-1000")
    view(phone, "card")
    [puzzle] = saved(tmp_path)
    assert (puzzle["name"], puzzle["size"], puzzle["ean"]) == ("", 1000, BOX)
    assert phone.outside == []


def test_database_without_the_number_of_pieces(open_phone, database, tmp_path):
    database[BOX] = {"title": "Kot na oknie, puzzle", "category": "", "images": []}
    phone = open_phone()
    open_shelf(phone)
    show(phone, BOX, "#empty")
    wait_for(phone, "size")
    phone.click("#size-500")
    view(phone, "card")
    expect(phone.locator("#big")).to_have_attribute("aria-label", "Kot na oknie, 500 elementów")


def test_box_answers_which_puzzle_it_was(open_phone, database, tmp_path):
    put(tmp_path, "cat", "Kot", 2, ean=BOX)
    phone = open_phone()
    start(phone)
    phone.click("#big")
    count(phone, "1 element")
    phone.click("#pause")
    finish(phone)
    view(phone, "ready")
    phone.click("#which")
    view(phone, "shelf")
    show(phone, BOX)
    view(phone, "ready")
    assert [event["puzzle"] for event in last_events(tmp_path) if event["type"] == "puzzle"] == ["puzzle-cat"]
    assert database["asked"] == []


NAMES = [
    ("Trefl Puzzle 1000 Elementów - Psy W Ogrodzie", "Trefl", 1000, "Psy W Ogrodzie"),
    ("Castorland VIEW OF PORTOFINO 4000 pc Jigsaw Puzzle", "Castorland", 4000, "View Of Portofino"),
    ("Castorland Steam Train Jigsaw Puzzle Set, 1000 Piece", "Castorland", 1000, "Steam Train"),
    ("Schmidt By The Sea Jigsaw Puzzle (1000 Piece)", "Schmidt", 1000, "By The Sea"),
    ("New York, Dark Night, a 1000-piece Puzzle by Schmidt Spiele", "Schmidt Spiele", 1000, "New York, Dark Night"),
    ("Schmidt Spiele 58561 - Paris: Blumenmarkt, 1000 Teile Puzzle", "Schmidt Spiele", 1000, "Paris: Blumenmarkt"),
    ("Ravensburger The Toy Shop 1.000 Piece Puzzle for Adults & Kids Age 12", "Ravensburger", 1000, "The Toy Shop"),
    ("ŁÓDŹ NOCĄ puzzle", "", None, "Łódź Nocą"),
    ("Puzzle 1000", "Trefl", None, ""),
]


def test_names_and_numbers_from_the_titles_of_shops(run_server, open_device):
    page = open_device(run_server())
    found = page.evaluate(
        """async items => {
            const { puzzleIn } = await import('/barcode.js');
            return items.map(([title, brand]) => puzzleIn({ items: [{ title, brand }] }));
        }""",
        NAMES,
    )
    assert [(puzzle["size"], puzzle["name"]) for puzzle in found] == [(size, name) for *_, size, name in NAMES]
