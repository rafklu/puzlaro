import pytest

from app.photos import AFTER_CLICK, WHEN_IDLE, Album, PhotoPlan, Request, placed


@pytest.fixture
def plan():
    plan = PhotoPlan()
    assert plan.due(0) == "idle"  # a new camera takes its first photo at once
    return plan


def photos(plan, start, end, step=100):
    return [(now, reason) for now in range(start, end, step) if (reason := plan.due(now))]


def test_photo_is_taken_when_the_hand_is_gone(plan):
    plan.clicked(5000)
    assert photos(plan, 5000, 10_000) == [(5000 + AFTER_CLICK, "click")]


def test_clicks_within_the_waiting_time_share_a_photo(plan):
    for at in (5000, 5400, 6400):
        plan.clicked(at)
    assert photos(plan, 6400, 10_000) == [(6500, "click")]
    plan.clicked(10_000)
    assert photos(plan, 10_000, 15_000) == [(11_500, "click")]


def test_photo_every_20_seconds_when_nobody_clicks(plan):
    assert photos(plan, 100, 65_000) == [(20_000, "idle"), (40_000, "idle"), (60_000, "idle")]


def test_photo_after_a_click_postpones_the_idle_one(plan):
    plan.clicked(15_000)
    assert photos(plan, 15_000, 40_000) == [(16_500, "click"), (16_500 + WHEN_IDLE, "idle")]


def test_a_pause_gets_a_photo_and_then_nothing(plan):
    plan.clicked(5000)
    plan.paused(5500)  # the last piece and "Pauza" right after it share one
    times = [(now, reason) for now in range(5500, 60_000, 100) if (reason := plan.due(now, stopped=True))]
    assert times == [(7000, "pause")]
    assert plan.due(60_000) == "idle"  # the game goes on


def test_names_of_files():
    album = Album()
    assert album.file_name(Request(231, 215, "click"), "a") == "0215_z0231_kamera-1.jpg"
    assert album.file_name(Request(232, 215, "idle"), "b") == "0215_z0232_cisza_kamera-2.jpg"
    assert album.file_name(Request(1233, 1000, "click"), "a") == "1000_z1233_kamera-1.jpg"


def test_album_is_restored_from_the_log():
    album = Album()
    album.restore({"type": "start"})
    album.restore({"type": "take_photo", "number": 1, "count": 0, "reason": "idle"})
    album.restore({"type": "take_photo", "number": 2, "count": 1, "reason": "click"})
    album.restore({"type": "photo", "number": 2, "device": "b", "camera": 2})
    assert album.size == 1
    assert album.has(2, "b") and not album.has(2, "a")
    assert album.camera("b") == 2 and album.camera("c") == 3
    assert album.next_request(5, "click") == Request(3, 5, "click")


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        (None, {}),
        ("", {"markers": {}}),
        ("2,10,20,30,20,30,40,10,40", {"markers": {"2": [10, 20, 30, 20, 30, 40, 10, 40]}}),
        ("2,10,20", {}),
        ("5,1,1,2,1,2,2,1,2", {}),
        ("x", {}),
    ],
)
def test_markers_as_the_phone_writes_them(written, expected):
    assert placed(written) == expected
