import asyncio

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
    while not connection._waiting.empty():
        messages.append(asyncio.run(connection.next()))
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
