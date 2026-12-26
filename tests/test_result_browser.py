"""The photo of what we made, taken after a game in Chromium. Says nothing about real phones."""

import json
import re
import time

import pytest
from playwright.sync_api import expect
from test_app_browser import SETTLED, count, finish, start, view
from test_shelf_browser import last_events, open_shelf, put

LIVE = re.compile("live")


def play(page):
    start(page)
    page.click("#big")
    count(page, "1 element")
    page.click("#pause")
    finish(page)
    view(page, "ready")


def take(page):
    view(page, "shot")
    expect(page.locator("body")).to_have_attribute("data-camera", LIVE)
    page.wait_for_timeout(SETTLED)
    page.click("#big")


def photos(tmp_path):
    return sorted(file.name for file in tmp_path.glob("games/*/photos/efekt-*.jpg"))


@pytest.mark.parametrize("role", ["remote", "camera", "display"])
def test_any_device_takes_the_photo(run_server, open_device, tmp_path, role):
    port = run_server()
    player, other = open_device(port), open_device(port)
    other.click(f"#join-{role}")
    play(player)
    view(other, "ready")
    expect(other.locator("#result")).to_have_attribute("aria-label", "Sfotografuj puzzle")
    other.click("#result")
    take(other)
    view(other, "result")
    expect(other.locator("#big")).to_have_attribute("aria-label", re.compile("^Ułożone puzzle, 1 element, "))
    expect(other.locator("#big image")).to_have_attribute("href", re.compile("efekt-1"))
    assert photos(tmp_path) == ["efekt-1.jpg"]
    # Everybody sees it behind the result.
    expect(player.locator("#big image")).to_have_attribute("href", re.compile("efekt-1"))
    expect(player.locator("#result")).to_have_attribute("aria-label", "Zobacz ułożone")
    player.click("#result")
    view(player, "result")
    other.click("#back")
    view(other, "ready")

    player.click("#again")  # it was not sharp
    take(player)
    view(player, "result")
    expect(player.locator("#big image")).to_have_attribute("href", re.compile("efekt-2"))
    player.click("#back")
    view(player, "ready")
    assert photos(tmp_path) == ["efekt-1.jpg", "efekt-2.jpg"]
    player.click("#big")
    view(player, "remote")


def test_photo_waits_for_the_connection(run_server, open_device, tmp_path):
    page = open_device(run_server())
    play(page)
    page.route("**/games/*/result?*", lambda route: route.abort())
    page.click("#result")
    take(page)
    view(page, "result")
    expect(page.locator("#big image")).to_have_attribute("href", re.compile("^blob:"))
    page.wait_for_timeout(300)
    assert photos(tmp_path) == []
    page.unroute("**/games/*/result?*")
    page.reload()
    view(page, "result")
    expect(page.locator("#big image")).to_have_attribute("href", re.compile("efekt-1"))


def test_photo_on_the_card_of_a_puzzle(run_server, open_device, tmp_path):
    put(tmp_path, "cat", "Kot", 5, placed=5)
    put(tmp_path, "dog", "Pies", 5)
    page = open_device(run_server())
    open_shelf(page)
    page.click("#puzzle-puzzle-dog")
    view(page, "card")
    expect(page.locator("#result")).to_be_hidden()  # nobody has started it
    page.click("#back")
    view(page, "shelf")
    page.click("#puzzle-puzzle-cat")
    view(page, "card")
    page.click("#result")
    take(page)
    view(page, "result")
    expect(page.locator("#big")).to_have_attribute("aria-label", re.compile("^Kot, 5 elementów, "))
    page.click("#back")
    view(page, "card")
    expect(page.locator("#big image")).to_have_attribute("href", re.compile("efekt-1"))  # there is no box
    page.click("#result")  # now the photo, not the camera
    view(page, "result")
    expect(page.locator("#big image")).to_have_attribute("href", re.compile("efekt-1"))
    assert last_events(tmp_path)[-1]["type"] == "result"


def test_the_next_day_the_place_is_for_the_probe_again(run_server, open_device, tmp_path):
    now = int(time.time() * 1000)
    for hours, expected in ((5, "result"), (7, "probe")):
        at = now - hours * 3600 * 1000
        game = tmp_path / str(hours) / "games" / "2026-12-01_1000"
        game.mkdir(parents=True)
        log = [("start", at - 2000), ("click", at - 1000), ("finish", at)]
        lines = [json.dumps({"type": type, "id": f"event-{type}", "device": "device-a", "at": when, "received": when})
                 for type, when in log]  # fmt: skip
        (game / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        run_server.data = tmp_path / str(hours)
        page = open_device(run_server())
        page.click("#join-remote")
        view(page, "ready")
        expect(page.locator(f"#{expected}")).to_be_visible()
