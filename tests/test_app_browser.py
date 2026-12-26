"""The game in Chromium with several devices. Says nothing about real phones."""

import base64
import json
import re
import time

import pytest
from playwright.sync_api import expect

def view(page, name):
    expect(page.locator("body")).to_have_attribute("data-view", name)


def count(page, text):
    expect(page.locator("#count")).to_have_text(text)


def shape(page):
    page.wait_for_timeout(400)  # the animation takes 0.3 s
    return page.locator("#big path").first.get_attribute("d")


SETTLED = 550  # just after a screen changes, the second half of a double tap is ignored


def start(page):
    """Chooses "Układam" and starts the game."""
    view(page, "join")
    page.click("#join-remote")
    view(page, "ready")
    page.wait_for_timeout(SETTLED)
    page.click("#big")
    view(page, "remote")
    page.wait_for_timeout(SETTLED)


def finish(page):
    """Ends the game from the pause."""
    page.click("#finish")
    page.wait_for_timeout(SETTLED)
    page.click("#finish")


def join(page, role):
    view(page, "join")
    page.click(f"#join-{role}")
    view(page, role)
    page.wait_for_timeout(SETTLED)


def fill(page, selector):
    return page.locator(selector).first.evaluate("element => getComputedStyle(element).fill")


def events(tmp_path):
    [log] = (tmp_path / "games").glob("*/events.jsonl")
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_two_remotes(run_server, open_device):
    port = run_server()
    a, b = open_device(port), open_device(port)
    start(a)
    join(b, "remote")
    count(a, "0 elementów")
    empty = shape(a)
    around = a.locator("#cut").get_attribute("d")

    a.click("#big")
    count(a, "1 element")
    count(b, "1 element")
    assert shape(a) == shape(b) != empty
    assert a.locator("#cut").get_attribute("d") == b.locator("#cut").get_attribute("d") != around
    assert a.evaluate("tones") > 0
    assert b.evaluate("tones") == 0

    b.click("#big")
    count(a, "2 elementy")
    second = shape(a)
    a.click("#undo")  # removes the click of A, not the later one of B
    count(b, "1 element")
    assert shape(b) != second
    # Nothing more to take back on A: the other piece belongs to B.
    expect(a.locator("#undo")).to_have_attribute("aria-disabled", "true")
    count(a, "1 element")

    before = a.locator("#timer").text_content()
    b.click("#pause")
    expect(a.locator("#finish")).to_be_visible()
    expect(a.locator("#undo")).to_be_hidden()
    a.wait_for_timeout(3000)
    a.click("#pause")
    count(b, "1 element")
    after = a.locator("#timer").text_content()
    assert int(after[-2:]) - int(before[-2:]) <= 1  # the timer stood still
    expect(b.locator("#finish")).to_be_hidden()
    expect(b.locator("#undo")).to_be_visible()

    sounds = {page.evaluate("localStorage['puzlaro.sound']") for page in (a, b)}
    assert len(sounds) == 2


def test_clicks_from_two_remotes_at_the_same_time(run_server, open_device):
    port = run_server()
    a, b = open_device(port), open_device(port)
    start(a)
    join(b, "remote")
    burst = "for (let i = 0; i < 20; i++) setTimeout(() => document.getElementById('big').dispatchEvent(new MouseEvent('click', {bubbles: true})), i * 15)"
    a.evaluate(burst)
    b.evaluate(burst)
    count(a, "40 elementów")
    count(b, "40 elementów")


def test_clicks_without_the_brain_arrive_after_a_restart(run_server, open_device, tmp_path):
    first = run_server()
    page = open_device(first)
    start(page)
    page.click("#big")
    count(page, "1 element")
    run_server.stop()
    expect(page.locator("#offline")).to_be_visible(timeout=15000)
    tones = page.evaluate("tones")
    for _ in range(3):
        page.click("#big")
    count(page, "4 elementy")
    offline_shape = shape(page)
    page.wait_for_timeout(2500)

    run_server(first)
    expect(page.locator("#offline")).to_be_hidden(timeout=15000)
    count(page, "4 elementy")
    assert shape(page) == offline_shape
    assert page.evaluate("tones") == tones  # late confirmations are silent
    expect(page.locator("body")).to_have_attribute("data-view", "remote")
    clicks = [e for e in events(tmp_path) if e["type"] == "click"]
    assert len(clicks) == 4
    assert all(e["received"] - e["at"] > 1500 for e in clicks[1:])


def test_every_screen_says_that_there_is_no_connection(run_server, open_device):
    port = run_server()
    screens = {name: open_device(port) for name in ("remote", "join", "display", "stats", "camera")}
    start(screens["remote"])
    for name, page in screens.items():
        if name in ("display", "stats", "camera"):
            join(page, "display" if name == "stats" else name)
    screens["stats"].click("#show-stats")
    fresh = open_device(run_server.another())  # nobody has started a game there
    view(fresh, "join")
    screens["start"] = fresh
    for page in screens.values():
        expect(page.locator("#offline")).to_be_hidden()
    run_server.stop()
    for name, page in screens.items():
        expect(page.locator("#offline")).to_have_attribute(
            "aria-label", "Bez połączenia", timeout=15000
        )
    screens["remote"].click("#pause")
    expect(screens["remote"].locator("#big")).to_contain_text("Bez połączenia")


def test_game_works_without_websocket(run_server, open_device):
    port = run_server()
    broken = "window.WebSocket = class { constructor() { setTimeout(() => this.onclose?.()); } close() {} };"
    a, b = open_device(port, script=broken), open_device(port)
    start(a)
    join(b, "remote")
    for _ in range(5):
        a.click("#big")
    count(b, "5 elementów")
    b.click("#big")
    count(a, "6 elementów")


def test_keyboard_of_a_computer(run_server, open_device):
    port = run_server()
    laptop, watching = open_device(port, 1200, 800), open_device(port, 1200, 800)
    start(laptop)
    expect(laptop.locator("#keys")).to_have_text("Spacja liczy element")
    laptop.keyboard.press("Space")
    laptop.keyboard.press("Space")
    count(laptop, "2 elementy")
    expect(laptop.locator("#keys")).to_have_count(0)  # it has served its purpose
    laptop.keyboard.press("Backspace")
    count(laptop, "1 element")
    laptop.click("#undo")
    count(laptop, "0 elementów")
    laptop.keyboard.press("Space")  # the focus is still on "Cofnij"
    count(laptop, "1 element")
    laptop.click("#pause")
    expect(laptop.locator("#finish")).to_be_visible()
    laptop.keyboard.press("Backspace")  # does nothing in a pause
    laptop.keyboard.press("Space")  # only resumes
    expect(laptop.locator("#finish")).to_be_hidden()
    count(laptop, "1 element")

    join(watching, "display")  # only for watching, so the keyboard does nothing
    watching.keyboard.press("Space")
    watching.keyboard.press("Backspace")
    watching.wait_for_timeout(300)
    count(laptop, "1 element")


def test_computer_asks_for_the_address_once(run_server, open_device):
    port = run_server()
    laptop = open_device(port, 1200, 800)
    start(laptop)
    laptop.click("#pause")
    expect(laptop.locator("#big")).to_have_attribute("aria-label", "Podaj adres komputera")
    laptop.click("#pause")
    laptop.go_back()
    join(laptop, "display")
    laptop.click("#show-code")
    laptop.click("#big")
    expect(laptop.locator("h1")).to_have_text("Adres komputera")
    for wrong in ("localhost", "example.com", "8.8.8.8"):
        laptop.fill("#address", wrong)
        laptop.click("#save")
        expect(laptop.locator("#problem")).to_have_text("To nie wygląda na adres w sieci domowej.")
    laptop.fill("#address", "192.168.1.20")
    laptop.click("#save")
    view(laptop, "display")
    laptop.click("#show-code")
    expect(laptop.locator("#code")).to_be_visible()
    expect(laptop.locator("#big")).to_contain_text(f"192.168.1.20:{port}")
    laptop.click("#big")  # the way to correct it
    expect(laptop.locator("#address")).to_have_value("192.168.1.20")


def test_address_can_be_saved_before_the_page_is_ready(run_server, open_device):
    port = run_server()
    laptop = open_device(port, 1200, 800)
    waiting = []
    laptop.route("**/invitation", lambda route: waiting.append(route) if route.request.method == "GET" else route.continue_())
    laptop.goto(f"http://localhost:{port}/address.html")
    laptop.fill("#address", "localhost")
    laptop.click("#save")
    expect(laptop.locator("#problem")).to_have_text("To nie wygląda na adres w sieci domowej.")
    waiting[0].continue_()
    laptop.wait_for_timeout(300)
    expect(laptop.locator("#address")).to_have_value("localhost")  # what was typed stays


def test_finish_asks_once_more_and_shows_the_result(run_server, open_device):
    port = run_server()
    a, b = open_device(port), open_device(port)
    start(a)
    join(b, "camera")
    a.click("#big")
    finish = a.locator("#finish")
    expect(finish).to_be_hidden()
    a.click("#pause")
    finish.click()
    expect(finish).to_have_attribute("aria-label", "Na pewno?")
    red = finish.locator("path").evaluate("path => getComputedStyle(path).fill")
    assert red == "rgb(198, 40, 40)"
    view(b, "camera")
    a.wait_for_timeout(SETTLED)
    finish.click()
    view(a, "ready")
    view(b, "ready")
    expect(b.locator("#last")).to_have_text(re.compile(r"^1 element, 0:0\d$"))
    expect(b.locator("#return")).to_be_hidden()


def test_guest_code_is_on_the_remote_only_in_a_pause(run_server, browser):
    port = run_server()
    context = browser.new_context(
        ignore_https_errors=True, viewport={"width": 390, "height": 664}
    )
    page = context.new_page()
    page.goto(f"http://puzlaro.local:{port}/")
    start(page)
    code = page.locator("#code")
    page.click("#big")
    count(page, "1 element")
    expect(code).to_be_hidden()
    expect(page.locator("#status")).to_be_hidden()
    page.click("#pause")
    expect(code).to_be_in_viewport(ratio=1)
    expect(page.locator("#timer")).to_be_hidden()
    expect(page.locator("#status-count")).to_have_text("1")
    expect(page.locator("#status-word")).to_have_text("element")

    assert fill(page, "#status-count") != fill(page, "#role text")
    widest = page.evaluate(
        """() => {
            const number = document.getElementById('status-count').cloneNode();
            number.textContent = '8888';
            document.getElementById('status').append(number);
            const width = number.getComputedTextLength();
            number.remove();
            return width;
        }"""
    )
    assert widest < 95  # four digits fit between the tabs of the neighbours
    assert "puzlaro.local" in code.get_attribute("href")
    page.wait_for_timeout(500)
    box, piece = code.bounding_box(), page.locator("#big path").first.bounding_box()
    assert box["width"] == pytest.approx(box["height"], abs=1)
    assert box["width"] > piece["width"] * 0.55
    assert page.locator("#big").evaluate("g => getComputedStyle(g).transform") in (
        "none",
        "matrix(1, 0, 0, 1, 0, 0)",
    )  # not tilted
    page.locator("#big").dispatch_event("click")
    page.wait_for_timeout(500)
    expect(code).to_be_visible()  # a tap on the code changes nothing
    page.click("#pause")
    expect(code).to_be_hidden()
    expect(page.locator("#status")).to_be_hidden()
    count(page, "1 element")


@pytest.mark.parametrize(
    ("width", "height"), [(390, 797), (390, 664), (320, 568), (844, 390), (1200, 800)]
)
def test_remote_fills_the_screen_and_never_scrolls(run_server, open_device, width, height):
    page = open_device(run_server(), width, height)
    start(page)
    whole = {"x": 0, "y": 0, "width": width, "height": height}

    def colours():
        return [fill(page, s) for s in (".board", "#big .face", "#pause .face")]

    def check(*shown):
        assert page.locator("#jigsaw").bounding_box() == whole
        for piece in shown:
            expect(page.locator(f"#{piece}")).to_be_in_viewport(ratio=0.9)
        for piece in {"undo", "role", "finish"} - set(shown):
            expect(page.locator(f"#{piece}")).to_be_hidden()

    check("big", "undo", "pause")
    front = colours()
    page.click("#pause")
    expect(page.locator("#finish")).to_be_visible()
    back = colours()
    assert back[0] != front[0] and back[1] != front[1]
    assert (front[2], back[2]) == ("rgb(214, 208, 197)", "rgb(242, 166, 0)")  # out of the game, into it
    check("big", "role", "finish", "pause")
    page.mouse.move(width / 2, height / 2)
    page.mouse.wheel(0, 500)
    page.wait_for_timeout(500)
    assert page.locator("#jigsaw").bounding_box() == whole
    page.click("#pause")
    expect(page.locator("#finish")).to_be_hidden()
    assert colours() == front
    check("big", "undo", "pause")


@pytest.mark.parametrize(
    ("width", "height"), [(390, 797), (320, 568), (844, 390), (768, 1024), (982, 804)]
)
def test_texts_fit_on_their_pieces_on_every_screen(run_server, open_device, width, height):
    port = run_server()
    a, b = open_device(port, width, height), open_device(port, width, height)
    scale = min(width / 360, height / 640)

    def check(page, *expected):
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.scrollHeight") <= height
        shown = page.locator("#jigsaw > g:visible")
        assert set(expected) <= {piece.get_attribute("id") for piece in shown.all()}
        for piece in shown.all():
            # Tabs of the neighbours may take up both sides of a small piece, and of the
            # big one everywhere except its middle.
            corner = piece.locator(".seams").count() == 0
            for text in piece.locator("text").all():
                width_there = text.bounding_box()["width"] / scale
                assert width_there < (98 if corner else 250), text.text_content()

    view(a, "join")
    check(a, "join-remote", "join-camera", "join-display", "shelf")
    b.click("#join-camera")
    expect(b.locator("#cameras")).to_be_visible()  # a busy computer opens the camera slowly
    check(b, "big", "role", "shelf", "probe")
    b.click("#role")
    start(a)
    a.click("#big")
    count(a, "1 element")
    check(a, "big", "undo", "pause")
    view(b, "join")
    check(b, "join-remote", "join-camera", "join-display")
    join(b, "camera")
    check(b, "big", "role")
    b.keyboard.press("Space")  # now it counts pieces, so it has the buttons of a remote
    count(b, "2 elementy")
    check(b, "big", "undo", "pause")
    b.click("#undo")
    count(b, "1 element")
    b.click("#pause")
    check(b, "big", "role", "finish", "status", "pause")
    b.click("#pause")
    b.go_back()
    join(b, "display")
    a.click("#big")
    for button in ("#show-stats", "#show-code", "#show-code"):
        check(b, "big", "role", "show-stats", "show-code")
        b.click(button)
    a.click("#pause")
    check(a, "big", "role", "finish", "pause", "status")
    check(b, "big", "role", "status", "pause")
    a.click("#finish")
    check(a, "finish")
    a.click("#finish")
    view(a, "ready")
    check(a, "big", "role")


@pytest.mark.parametrize("width", [320, 390, 900])
@pytest.mark.parametrize("path", ["trust.html", "address.html", "puzzle.html?id=puzzle-cat"])
def test_pages_with_texts_are_sheets_with_pieces_around(run_server, open_device, width, path):
    port = run_server()
    page = open_device(port, width, 700)
    page.request.put(f"http://localhost:{port}/puzzles/puzzle-cat", data={"size": 500})
    page.goto(f"http://localhost:{port}/{path}")
    expect(page.locator("#back")).to_be_visible()
    # The sheet follows the text in the next frame, so the check waits for it to settle.
    page.wait_for_function(
        """width => {
            const box = element => element.getBoundingClientRect();
            const [text, face, board] = ['text', 'face', 'backdrop'].map(id => box(document.getElementById(id)));
            const pieces = [...document.querySelectorAll('.piece:not([hidden])')];
            const drawn = [...document.querySelectorAll('.face:not(#face)')].filter(path => path.getAttribute('d'));
            const middle = ({ left, right, top, bottom }) => [(left + right) / 2, (top + bottom) / 2];
            // Every button lies on a piece of its own, outside the sheet.
            const onPieces = pieces.every(piece => drawn.some(path => {
                const [[x, y], [a, b]] = [middle(box(piece)), middle(box(path))];
                return Math.abs(x - a) < 30 && Math.abs(y - b) < 30;
            }));
            return face.left <= text.left && text.right <= face.right
                && face.top <= text.top && text.bottom <= face.bottom
                && face.left >= 0 && face.right <= width && board.bottom >= face.bottom
                && pieces.length > 1 && drawn.length === pieces.length && onPieces;
        }""",
        arg=width,
        timeout=5000,
    )
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.locator("button:not(.piece), a:not(.piece)").count() == 0


def test_every_role_shows_the_same_game(run_server, browser):
    """All the states are in test_screens.py. Here: real devices, together."""
    port = run_server()

    def device():
        page = browser.new_context(
            ignore_https_errors=True, viewport={"width": 390, "height": 760}
        ).new_page()
        page.goto(f"http://puzlaro.local:{port}/")
        return page

    remote, laptop, phone, screen = (device() for _ in range(4))
    start(remote)
    join(laptop, "camera")
    join(phone, "camera")
    join(screen, "display")
    laptop.keyboard.press("Space")
    everyone = [remote, laptop, phone, screen]
    for page in everyone:
        count(page, "1 element")
        expect(page.locator("#timer")).to_be_visible()
    remote.wait_for_timeout(1200)
    times = [page.locator("#timer").text_content() for page in everyone]
    assert max(int(x[-2:]) for x in times) - min(int(x[-2:]) for x in times) <= 1

    def buttons(page):
        shown = page.locator("#jigsaw > g[role=button]:visible").all()
        return sorted(b.get_attribute("aria-label") for b in shown if b.get_attribute("id") != "big")

    assert buttons(remote) == buttons(laptop) == ["Cofnij", "Pauza"]
    assert buttons(phone) == ["Zmień rolę"]
    assert buttons(screen) == ["Pokaż kod QR", "Pokaż statystyki", "Zmień rolę"]
    laptop.click("#pause")
    for page in everyone:
        expect(page.locator("#code")).to_be_visible()
        expect(page.locator("#status-count")).to_have_text("1")
        expect(page.locator("#timer")).to_have_count(0)
    assert buttons(remote) == buttons(laptop) == ["Wznów", "Zakończ grę", "Zmień rolę"]
    assert buttons(phone) == buttons(screen) == ["Zmień rolę"]


def test_phone_display_follows_the_game(run_server, open_device):
    port = run_server()
    phone, screen = open_device(port), open_device(port)
    start(phone)
    join(screen, "display")
    empty = screen.locator("#cut").get_attribute("d")
    phone.click("#big")
    count(screen, "1 element")
    expect(screen.locator("#total")).to_have_text(re.compile(r"^czas gry 0:0\d$"))
    screen.wait_for_timeout(400)
    phone_shape = phone.locator("#cut").get_attribute("d")
    assert screen.locator("#cut").get_attribute("d") == phone_shape != empty
    screen.click("#big")  # only informs
    screen.wait_for_timeout(300)
    count(phone, "1 element")


def test_statistics_and_code_on_the_phone_display(run_server, browser):
    port = run_server()

    def device():
        page = browser.new_context(
            ignore_https_errors=True, viewport={"width": 390, "height": 760}
        ).new_page()
        page.goto(f"http://puzlaro.local:{port}/")
        return page

    phone, screen = device(), device()
    start(phone)
    join(screen, "display")
    screen.click("#show-stats")
    expect(screen.locator("#big")).to_contain_text("dwóch elementach")
    phone.click("#big")
    phone.wait_for_timeout(1100)
    phone.click("#big")
    expect(screen.locator("#stats-recent")).to_have_text("2")
    expect(screen.locator("#stats-fastest")).to_have_text(re.compile(r"^1,[1-6] s$"))
    screen.click("#show-code")
    expect(screen.locator("#code")).to_be_visible()
    expect(screen.locator("#stats-recent")).to_have_count(0)
    screen.click("#show-code")
    expect(screen.locator("#code")).to_be_hidden()
    expect(screen.locator("#total")).to_be_visible()


def photo_files(tmp_path):
    return sorted(p.name for p in (tmp_path / "games").glob("*/photos/*.jpg"))


def wait_for_photos(page, tmp_path, number, seconds):
    for _ in range(int(seconds * 10)):
        if len(photo_files(tmp_path)) >= number:
            break
        page.wait_for_timeout(100)
    return photo_files(tmp_path)


def test_second_phone_as_a_camera(run_server, open_device, tmp_path):
    port = run_server()
    remote, camera = open_device(port), open_device(port)
    start(remote)
    join(camera, "camera")
    first = wait_for_photos(camera, tmp_path, 1, 5)
    assert first == ["0000_z0001_cisza_kamera-1.jpg"]
    expect(camera.locator("#photos")).to_have_text("1 zdjęcie")
    expect(camera.locator("body")).to_have_attribute("data-camera", "live")

    remote.click("#big")
    remote.wait_for_timeout(500)
    remote.click("#big")
    names = wait_for_photos(camera, tmp_path, 2, 5)
    assert names[1:] == ["0002_z0002_kamera-1.jpg"]  # one photo for both clicks
    camera.wait_for_timeout(1500)
    assert len(photo_files(tmp_path)) == 2

    [path] = (tmp_path / "games").glob("*/photos/0002*.jpg")
    size = remote.evaluate(
        """async data => {
            const bytes = Uint8Array.from(atob(data), c => c.charCodeAt(0));
            const picture = await createImageBitmap(new Blob([bytes], { type: 'image/jpeg' }));
            return [picture.width, picture.height];
        }""",
        base64.b64encode(path.read_bytes()).decode(),
    )
    entry = events(tmp_path)[-1]
    assert (entry["type"], [entry["width"], entry["height"]]) == ("photo", size)
    assert size[0] * size[1] >= 1920 * 1080

    remote.click("#pause")
    assert wait_for_photos(camera, tmp_path, 3, 5)[-1] == "0002_z0003_kamera-1.jpg"
    remote.wait_for_timeout(2500)
    assert len(photo_files(tmp_path)) == 3  # one in a pause, however long


def test_closed_camera_leaves_a_hole_on_the_remote(run_server, open_device, tmp_path):
    port = run_server()
    remote, camera, screen = open_device(port), open_device(port), open_device(port)
    start(remote)
    join(camera, "camera")
    join(screen, "display")
    assert wait_for_photos(camera, tmp_path, 1, 5)
    expect(remote.locator("#no-camera")).to_be_hidden()
    camera.close()
    expect(remote.locator("#no-camera")).to_have_attribute("aria-label", "Brak kamery", timeout=15000)
    expect(screen.locator("#no-camera")).to_be_visible()
    remote.click("#big")  # the game goes on
    count(remote, "1 element")


def test_camera_that_changes_its_role_is_not_missed(run_server, open_device, tmp_path):
    port = run_server()
    remote, camera = open_device(port), open_device(port)
    start(remote)
    join(camera, "camera")
    assert wait_for_photos(camera, tmp_path, 1, 5)
    camera.click("#role")
    view(camera, "join")
    expect(camera.locator("body")).to_have_attribute("data-camera", "")
    remote.wait_for_timeout(11500)
    expect(remote.locator("#no-camera")).to_be_hidden()


def test_photos_wait_on_the_phone_until_they_can_be_sent(run_server, open_device, tmp_path):
    port = run_server()
    remote, camera = open_device(port), open_device(port)
    start(remote)
    camera.route("**/photos/**", lambda route: route.abort())
    join(camera, "camera")
    remote.click("#big")
    camera.wait_for_timeout(2500)
    expect(camera.locator("#photos")).to_have_text("0 zdjęć, 2 w kolejce")
    assert photo_files(tmp_path) == []
    camera.unroute("**/photos/**")
    camera.reload()  # the waiting photos survive it
    names = wait_for_photos(camera, tmp_path, 2, 8)
    assert names[:2] == ["0000_z0001_cisza_kamera-1.jpg", "0001_z0002_kamera-1.jpg"]


def test_laptop_is_a_camera_a_display_and_a_space_bar_remote(run_server, open_device, tmp_path):
    port = run_server()
    laptop = open_device(port, 1200, 800)
    start(laptop)
    laptop.go_back()
    join(laptop, "camera")
    assert wait_for_photos(laptop, tmp_path, 1, 5)
    expect(laptop.locator("#pause")).to_be_hidden()
    laptop.keyboard.press("Space")
    laptop.keyboard.press("Space")
    laptop.keyboard.press("Backspace")
    count(laptop, "1 element")
    assert wait_for_photos(laptop, tmp_path, 2, 5)[-1] == "0001_z0002_kamera-1.jpg"
    laptop.reload()  # it is still a camera
    view(laptop, "camera")
    expect(laptop.locator("body")).to_have_attribute("data-camera", "live")
    laptop.keyboard.press("Space")
    assert len(wait_for_photos(laptop, tmp_path, 3, 6)) >= 3
    laptop.click("#pause")
    expect(laptop.locator("#pause")).to_have_attribute("aria-label", "Wznów")
    laptop.keyboard.press("Space")
    expect(laptop.locator("#pause")).to_have_attribute("aria-label", "Pauza")
    count(laptop, "2 elementy")


def test_device_without_a_camera_says_so(run_server, open_device):
    port = run_server()
    refused = "navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('', window.denied ?? 'NotAllowedError'); };"
    page = open_device(port, script=refused)
    start(page)
    page.go_back()
    join(page, "camera")
    expect(page.locator("#camera-problem")).to_have_text("Brak zgody na kamerę")
    page.evaluate("window.denied = 'NotFoundError'")
    page.click("#big")
    expect(page.locator("#camera-problem")).to_have_text("Nie ma tu kamery")


def test_double_tap_on_start_does_not_count_a_piece(run_server, open_device):
    page = open_device(run_server())
    page.click("#join-remote")
    view(page, "ready")
    page.evaluate(
        """async () => {
            const tap = () => document.getElementById('big').dispatchEvent(new MouseEvent('click', { bubbles: true }));
            tap();
            while (document.body.dataset.view !== 'remote') await new Promise(requestAnimationFrame);
            tap();
        }"""
    )
    page.wait_for_timeout(500)
    count(page, "0 elementów")
    page.click("#big")
    count(page, "1 element")


def test_roles_first_and_then_everyone_starts_together(run_server, open_device, tmp_path):
    port = run_server()
    remote, camera, screen = (open_device(port) for _ in range(3))
    for page, role in ((remote, "remote"), (camera, "camera"), (screen, "display")):
        view(page, "join")
        page.click(f"#join-{role}")
        view(page, "ready")
    # The camera can be aimed before the start, and the others see that it is ready.
    expect(camera.locator("body")).to_have_attribute("data-camera", "live")
    for page in (remote, camera, screen):
        expect(page.locator("#cameras")).to_have_text("1 kamera")
    screen.click("#big")  # only for watching, so it does not start the game
    remote.wait_for_timeout(500)
    assert not (tmp_path / "games").exists()

    remote.click("#big")
    view(remote, "remote")
    view(camera, "camera")
    view(screen, "display")
    assert wait_for_photos(camera, tmp_path, 1, 5) == ["0000_z0001_cisza_kamera-1.jpg"]
    remote.wait_for_timeout(SETTLED)
    remote.click("#big")
    count(screen, "1 element")

    remote.click("#pause")
    finish(remote)
    for page in (remote, camera, screen):
        view(page, "ready")  # in the same roles, for the next game
    expect(camera.locator("body")).to_have_attribute("data-camera", "live")
    camera.click("#big")  # a camera can start it too
    view(camera, "camera")
    view(remote, "remote")
    count(remote, "0 elementów")


def test_live_picture_reacts_to_a_tap_everywhere(run_server, open_device):
    """The picture is seen through a hole in the board, but the hole is still a button."""
    camera = open_device(run_server())
    camera.click("#join-camera")
    view(camera, "ready")
    expect(camera.locator("body")).to_have_attribute("data-camera", "live")
    box = camera.locator("#big").bounding_box()
    missed = camera.evaluate(
        """box => {
            const missed = [];
            for (const x of [.25, .4, .5, .6, .75]) for (const y of [.25, .4, .5, .6, .75]) {
                const hit = document.elementFromPoint(box.x + x * box.width, box.y + y * box.height);
                if (hit?.closest('g')?.id !== 'big') missed.push([x, y]);
            }
            return missed;
        }""",
        box,
    )
    assert missed == []
    camera.mouse.click(box["x"] + box["width"] * 0.4, box["y"] + box["height"] * 0.6)
    view(camera, "camera")


def test_role_chosen_before_the_start_survives_a_reload(run_server, open_device):
    port = run_server()
    page = open_device(port)
    page.click("#join-remote")
    view(page, "ready")
    page.reload()
    view(page, "ready")
    page.evaluate(
        """() => {
            const role = JSON.parse(localStorage['puzlaro.role']);
            localStorage['puzlaro.role'] = JSON.stringify({ ...role, at: role.at - 24 * 3600 * 1000 });
        }"""
    )
    page.reload()  # the next day the device is asked again
    view(page, "join")


def test_waiting_game_can_be_continued(run_server, open_device, tmp_path):
    folder = tmp_path / "games" / "2026-12-25_1930"
    folder.mkdir(parents=True)
    at = int(time.time() * 1000) - 20 * 3600 * 1000
    log = [{"type": "start", "id": "start-01"}, {"type": "click", "id": "click-01"}]
    lines = [json.dumps({**e, "device": "device-a", "at": at, "received": at}) for e in log]
    (folder / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    port = run_server()
    a, b = open_device(port), open_device(port)
    for page, role in ((a, "remote"), (b, "display")):
        expect(page.locator("#last")).to_contain_text("1 element")
        page.click(f"#join-{role}")
        view(page, "ready")
    expect(b.locator("#return")).to_be_hidden()
    a.click("#return")
    view(a, "remote")
    view(b, "display")
    count(b, "1 element")


@pytest.mark.parametrize("size", [(390, 797), (390, 664), (320, 568), (768, 1024), (844, 390)])
def test_pieces_are_equal_squares_and_fit_on_the_screen(run_server, open_device, size):
    page = open_device(run_server())
    layout = page.evaluate(
        "async size => (await import('/shape.js')).layoutFor(...size)", list(size)
    )
    assert layout["width"] / layout["height"] == pytest.approx(size[0] / size[1])
    assert layout["left"] >= 0
    assert layout["left"] + 2 * layout["size"] <= layout["width"]
    assert layout["top"] >= 0
    assert layout["top"] + 4 * layout["size"] <= layout["height"]


def test_every_screen_has_its_own_way_back(run_server, open_device):
    """An app opened from the home screen icon on an iPhone has no back button."""
    port = run_server()
    page = open_device(port, height=664)
    start(page)
    change = page.locator("#role")
    expect(change).to_be_hidden()
    page.click("#pause")
    page.click("#role")
    for role in ("camera", "display"):
        join(page, role)
        page.click("#role")
    view(page, "join")
    page.click("#join-remote")
    page.reload()  # the role is remembered, the way back must still work
    view(page, "remote")
    page.click("#role")
    view(page, "join")

    # Opened directly, so there is nothing in the history to go back to.
    for path, up in (("trust.html", "/probe.html"), ("probe.html", "/"), ("address.html", "/"), ("puzzle.html?id=x", "/")):
        page.goto(f"http://localhost:{port}/{path}")
        page.click("#back")
        page.wait_for_url(f"http://localhost:{port}{up}")


def test_role_survives_a_reload_and_back_leads_to_the_choice(run_server, open_device):
    port = run_server()
    page = open_device(port)
    start(page)
    page.reload()
    view(page, "remote")
    page.go_back()
    view(page, "join")


def test_shape_depends_only_on_the_number_of_pieces(run_server, open_device):
    page = open_device(run_server())
    result = page.evaluate(
        """async () => {
            // Two copies: one device joins late, the other counts from the start.
            const [late, early] = [await import('/shape.js?late'), await import('/shape.js?early')];
            const rim = ['h0,1', 'h1,1', 'v2,1', 'v2,2', 'h1,3', 'h0,3', 'v0,2', 'v0,1'];
            const last = late.outlines(late.shapeAfter(200));
            let fewest = rim.length;
            for (let n = 1; n <= 1001; n++) {  // also when the shapes start again
                const [now, before] = [early.shapeAfter(n), early.shapeAfter(n - 1)];
                fewest = Math.min(fewest, rim.filter(name => now(name).s !== before(name).s).length);
            }
            const same = early.outlines(early.shapeAfter(200));
            return { same: ['big', 'around'].every(part => last[part] === same[part]), fewest };
        }"""
    )
    assert result["same"]
    assert result["fewest"] >= 4  # every click is clearly visible


# Lines of the jigsaw near the top of the screen, which no screen joins into bigger pieces.
EDGES = """() => {
    const cut = [...document.querySelectorAll('#cut, .cut')].find(line => line.getBoundingClientRect().width);
    const { x, y } = cut.ownerSVGElement.getBoundingClientRect();
    const scale = cut.ownerSVGElement.getBoundingClientRect().width / cut.ownerSVGElement.viewBox.baseVal.width;
    return cut.getAttribute('d').split('M').slice(1).map(part => {
        const numbers = part.match(/-?[\\d.]+/g).map(Number);
        const points = [];
        for (let i = 0; i < numbers.length; i += 2) {
            points.push([x + scrollX + numbers[i] * scale, y + scrollY + numbers[i + 1] * scale]);
        }
        return points;
    }).filter(points => points.every(([, y]) => y < 165));
}"""


def same_background(one, other):
    assert len(one) == len(other) > 2
    return all(
        abs(a - b) < 2  # pages with texts are laid out in whole points
        for line, twin in zip(one, other, strict=True)
        for point, second in zip(line, twin, strict=True)
        for a, b in zip(point, second, strict=True)
    )


def test_only_a_placed_piece_changes_the_background(run_server, open_device):
    port = run_server()
    phone, other = open_device(port), open_device(port)

    def background(page=phone):
        page.wait_for_timeout(400)  # the pieces move for 300 ms
        return page.evaluate(EDGES)

    start(phone)
    join(other, "remote")
    first = background()
    phone.click("#big")
    count(other, "1 element")
    placed = background()
    assert not same_background(first, placed)
    assert same_background(placed, background(other))

    phone.click("#undo")
    count(phone, "0 elementów")
    assert same_background(first, background())
    phone.click("#big")
    count(other, "1 element")
    phone.click("#pause")
    assert same_background(placed, background())
    phone.reload()
    expect(phone.locator("#finish")).to_be_visible()
    assert same_background(placed, background())
    phone.wait_for_timeout(SETTLED)
    finish(phone)
    view(phone, "ready")
    assert same_background(placed, background())
    phone.wait_for_timeout(SETTLED)
    phone.click("#big")
    count(phone, "0 elementów")
    assert same_background(placed, background())  # another game
    for path in ["/?shelf", "/trust.html", "/probe.html", "/puzzle.html", "/"]:
        phone.goto(f"http://localhost:{port}{path}")
        assert same_background(placed, background()), path
