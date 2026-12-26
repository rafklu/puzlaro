import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.brain import Brain
from app.game import IDLE_LIMIT
from app.hub import SILENCE_LIMIT, SOUNDS, Hub
from app.storage import Storage

START = 1_798_313_400_000


class Room:
    def __init__(self, path):
        self.now = START
        self.hub = Hub(Brain(Storage(path)), lambda: self.now)

    def join(self, name, **hello):
        connection = self.hub.connect()
        self.hub.receive(connection, {"type": "hello", "device": f"device-{name}", **hello})
        return connection, received(connection)[-1]


def received(connection):
    messages = []
    # In a thread of its own: after the browser tests Playwright leaves its loop in this one.
    with ThreadPoolExecutor(1) as thread:
        while not connection._waiting.empty():
            messages.append(thread.submit(asyncio.run, connection.next()).result(15))
    return messages


@pytest.fixture
def room(tmp_path):
    return Room(tmp_path)


def test_every_device_gets_its_own_sound(room):
    sounds = [room.join(i)[1]["sound"] for i in range(SOUNDS + 3)]
    assert sounds == list(range(SOUNDS + 3))


def test_returning_device_keeps_its_sound(room):
    a, first = room.join("a")
    room.hub.disconnect(a)
    room.join("b")
    assert room.join("a")[1]["sound"] == first["sound"]


def test_device_keeps_its_sound_after_a_restart_if_it_is_free(room):
    assert room.join("a", sound=4)[1]["sound"] == 4
    assert room.join("b", sound=4)[1]["sound"] == 0


def test_sounds_of_absent_devices_are_reused_when_they_run_out(room):
    for i in range(SOUNDS):
        connection, _ = room.join(i)
        room.hub.disconnect(connection)
    assert room.join("new")[1]["sound"] < SOUNDS


def test_welcome_lists_actions_that_were_already_recorded(room):
    a, _ = room.join("a")
    room.hub.receive(a, {"type": "start", "id": "start-01"})
    game = received(a)[-1]["state"]["game"]
    room.hub.receive(a, {"type": "click", "id": "click-01", "game": game, "at": room.now})
    _, welcome = room.join("a", pending=["click-01", "click-02"])
    assert welcome["known"] == ["click-01"]
    assert (welcome["state"]["count"], welcome["state"]["mine"]) == (1, 1)


def test_closing_an_idle_game_is_announced(room):
    a, _ = room.join("a")
    room.hub.receive(a, {"type": "start", "id": "start-01"})
    game = received(a)[-1]["state"]["game"]
    room.hub.receive(a, {"type": "click", "id": "click-01", "game": game, "at": room.now})
    received(a)
    room.now += IDLE_LIMIT
    a.last_seen = room.now
    room.hub.tick()
    assert received(a)[-1]["state"]["status"] == "idle"


def test_silent_device_is_disconnected(room):
    a, _ = room.join("a")
    room.now += SILENCE_LIMIT + 1
    room.hub.tick()
    assert a.closed
    assert room.hub.connections == []


@pytest.mark.parametrize(
    "message",
    [
        None,
        [],
        "x",
        {},
        {"type": []},
        {"type": "click"},
        {"type": "click", "id": "click-01", "game": None, "at": "now"},
        {"type": "click", "id": "../../x", "game": "x"},
        {"type": "click", "id": "click-01", "game": "x", "at": float("nan")},
        {"type": "start", "id": "start-01", "utc_offset": 10**9},
        {"type": "hello", "device": "device-a", "pending": 5},
    ],
)
def test_malformed_messages_do_no_harm(room, message):
    a, _ = room.join("a")
    room.hub.receive(a, message)
    assert room.hub.brain.current is None
    assert received(a) == []


def test_device_must_introduce_itself_first(room):
    connection = room.hub.connect()
    room.hub.receive(connection, {"type": "start", "id": "start-01"})
    assert room.hub.brain.current is None


# Cameras


def camera(room, name="camera"):
    connection, _ = room.join(name, roles=["camera"])
    return connection


def begin(room):
    a, _ = room.join("a", roles=["remote"])
    room.hub.receive(a, {"type": "start", "id": "start-01"})
    return a, received(a)[-1]["state"]["game"]


def run(room, seconds, *alive, step=200):
    """Lets the time pass. Devices in `alive` keep sending heartbeats."""
    for _ in range(int(seconds * 1000 / step)):
        room.now += step
        if room.now % 4000 < step:
            for connection in alive:
                room.hub.receive(connection, {"type": "heartbeat"})
        room.hub.tick()


def requests(connection):
    return [
        (m["number"], m["reason"]) for m in received(connection) if m["type"] == "take_photo"
    ]


def click(room, connection, game, id):
    message = {"type": "click", "id": id, "game": game, "at": room.now}
    room.hub.receive(connection, message)


def test_camera_photographs_after_clicks_and_when_idle(room):
    a, game = begin(room)
    c = camera(room)
    run(room, 1, a, c)
    assert requests(c) == [(1, "idle")]
    click(room, a, game, "click-01")
    run(room, 1, a, c)
    click(room, a, game, "click-02")
    assert requests(c) == []
    run(room, 1, a, c)
    assert requests(c) == [(2, "click")]
    run(room, 41, a, c)
    assert requests(c) == [(3, "idle"), (4, "idle")]
    assert requests(a) == []


def test_every_camera_gets_the_same_request(room):
    a, _ = begin(room)
    c1, c2 = camera(room, "one"), camera(room, "two")
    run(room, 21, a, c1, c2)
    assert requests(c1) == requests(c2) == [(1, "idle"), (2, "idle")]


def test_one_photo_in_a_pause_and_none_after_the_end(room):
    a, game = begin(room)
    c = camera(room)
    run(room, 1, a, c)
    received(c)
    room.hub.receive(a, {"type": "pause", "id": "pause-01", "game": game, "at": room.now})
    run(room, 60, a, c)
    assert requests(c) == [(2, "pause")]
    room.hub.receive(a, {"type": "resume", "id": "resume-1", "game": game, "at": room.now})
    run(room, 1, a, c)
    assert len(requests(c)) == 1
    room.hub.receive(a, {"type": "finish", "id": "finish-1", "game": game, "at": room.now})
    run(room, 60, a, c)
    assert requests(c) == []


def test_last_piece_has_a_photo_also_when_the_game_ends_at_once(room):
    a, game = begin(room)
    c = camera(room)
    run(room, 1, a, c)
    received(c)
    click(room, a, game, "click-01")
    room.hub.receive(a, {"type": "pause", "id": "pause-01", "game": game, "at": room.now})
    room.hub.receive(a, {"type": "finish", "id": "finish-1", "game": game, "at": room.now})
    run(room, 30, a, c)
    assert requests(c) == [(2, "pause")]
    assert room.hub.brain.current.album.request(2).count == 1


def test_warning_when_the_photos_may_not_fit(room):
    a, _ = begin(room)
    free = [0]
    room.hub.free_space = lambda: free[0]

    def low():
        room.hub.changed()
        return received(a)[-1]["low_space"]

    assert low() is False  # without a camera there are no photos
    camera(room)
    assert low() is True
    free[0] = 5 * 10**9
    assert low() is False
    camera(room, "another")
    assert low() is True
    room.hub.describe = lambda puzzle: {"id": "puzzle-cat", "size": 500, "placed": 400}
    assert low() is False


def status(room, connection):
    room.hub._broadcast(room.now)
    return received(connection)[-1]["state"]["camera"]


def test_game_without_a_camera_does_not_miss_it(room):
    a, _ = begin(room)
    run(room, 60, a)
    assert status(room, a) == {"working": 0, "lost": False}


def test_closed_camera_is_reported_within_15_seconds(room):
    a, _ = begin(room)
    c = camera(room)
    run(room, 5, a, c)
    assert status(room, a) == {"working": 1, "lost": False}
    room.hub.disconnect(c)
    run(room, 2, a)
    assert status(room, a)["lost"] is False  # it may be just a short break
    received(a)
    run(room, 13, a)
    # announced without being asked
    states = [m["state"] for m in received(a) if m["type"] == "state"]
    assert states[-1]["camera"] == {"working": 0, "lost": True}
    camera(room)
    assert status(room, a) == {"working": 1, "lost": False}


def test_camera_that_changed_its_role_is_not_missed(room):
    a, _ = begin(room)
    c = camera(room)
    room.hub.receive(c, {"type": "hello", "device": "device-camera", "roles": ["display"]})
    run(room, 60, a, c)
    assert status(room, a)["lost"] is False


def test_camera_that_broke_down_is_missed(room):
    a, _ = begin(room)
    c = camera(room)
    room.hub.receive(
        c, {"type": "hello", "device": "device-camera", "roles": [], "camera_failed": True}
    )
    run(room, 15, a, c)
    assert status(room, a)["lost"] is True


def test_another_phone_can_replace_a_lost_camera(room):
    a, _ = begin(room)
    c = camera(room, "old")
    run(room, 5, a, c)
    room.hub.disconnect(c)
    run(room, 15, a)
    assert status(room, a)["lost"] is True
    new = camera(room, "new")
    run(room, 15, a, new)
    assert status(room, a) == {"working": 1, "lost": False}


def test_everyone_hears_which_puzzle_it_is(tmp_path):
    room = Room(tmp_path)
    room.hub.describe = lambda puzzle: puzzle and {"id": puzzle, "name": "Kot", "size": 500}
    a, welcome = room.join("a")
    assert welcome["next_puzzle"] is None
    room.hub.brain.next_puzzle = "puzzle-cat"
    room.hub.changed()
    assert received(a)[-1]["next_puzzle"]["name"] == "Kot"
    room.hub.receive(a, {"type": "start", "id": "start-01"})
    news = received(a)[-1]
    assert news["next_puzzle"] is None and news["state"]["puzzle"]["name"] == "Kot"
