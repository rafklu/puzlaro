import json
import random

import pytest

from app.brain import Brain, UnknownPhoto
from app.game import IDLE_LIMIT, Outcome
from app.storage import Storage

START = 1_798_313_400_000  # 2026-12-26 19:30 UTC
SECOND = 1000
MINUTE = 60 * SECOND
A, B = "phone-a", "phone-b"


@pytest.fixture
def brain(tmp_path):
    return Brain(Storage(tmp_path))


def lines(tmp_path, game_id):
    text = (tmp_path / "games" / game_id / "events.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def act(brain, type, id, at, device=A, now=None):
    return brain.act(brain.current.game.id, type, id, device, at, now or at)


def test_start_creates_a_folder_in_the_time_zone_of_the_device(brain, tmp_path):
    assert brain.start("s", A, START, 60)
    assert brain.current.game.id == "2026-12-26_2030"
    assert [e["type"] for e in lines(tmp_path, "2026-12-26_2030")] == ["start"]


def test_second_start_joins_the_open_game(brain):
    brain.start("s1", A, START)
    first = brain.current.game.id
    assert brain.start("s2", B, START + 100) is False
    assert brain.current.game.id == first


def test_two_games_in_one_minute_have_separate_folders(brain):
    brain.start("s1", A, START)
    act(brain, "finish", "f", START + SECOND)
    assert brain.start("s2", A, START + 2 * SECOND)
    assert brain.current.game.id == "2026-12-26_1930-2"


def test_repeated_start_does_not_open_another_game(brain):
    brain.start("s1", A, START)
    act(brain, "finish", "f", START + SECOND)
    assert brain.start("s1", A, START) is False


def test_only_a_placed_piece_changes_the_number_of_all_pieces(brain, tmp_path):
    assert brain.pieces == 0
    brain.start("s1", A, START)
    first = brain.current.game.id
    act(brain, "click", "c1", START + SECOND)
    act(brain, "click", "c1", START + SECOND)  # sent again
    act(brain, "click", "c2", START + 2 * SECOND)
    assert brain.pieces == 2
    act(brain, "undo", "u1", START + 3 * SECOND)
    act(brain, "undo", "u2", START + 3 * SECOND, B)  # nothing to take back
    assert brain.pieces == 1
    act(brain, "pause", "p", START + 4 * SECOND)
    act(brain, "finish", "f", START + 5 * SECOND)
    brain.start("s2", A, START + MINUTE)
    assert brain.pieces == 1
    brain.act(first, "click", "late", B, START + 2 * SECOND, START + MINUTE)
    act(brain, "click", "c3", START + MINUTE + SECOND)
    assert brain.pieces == 3
    brain.discard(first, START + 2 * MINUTE)
    assert brain.pieces == Brain(Storage(tmp_path)).pieces == 3


def test_photo_of_what_we_made(brain, tmp_path):
    brain.start("s", A, START)
    game = brain.current.game.id
    act(brain, "click", "c", START + SECOND)
    assert (brain.state(START + SECOND)["ended_at"], brain.state(START + SECOND)["result"]) == (None, None)
    act(brain, "finish", "f", START + MINUTE)
    assert brain.state(START + 5 * MINUTE)["ended_at"] == START + MINUTE

    def upload(id):
        folder = brain.result_folder(game, id)
        folder.mkdir(exist_ok=True)
        file = folder / f".{id}.part"
        file.write_bytes(id.encode())
        brain.add_result(game, id, B, START + 2 * MINUTE, START + 2 * MINUTE, file, width=4, height=3)

    upload("photo-1")
    assert brain.result_folder(game, "photo-1") is None  # sent again
    upload("photo-2")
    photos = tmp_path / "games" / game / "photos"
    assert sorted(file.name for file in photos.iterdir()) == ["efekt-1.jpg", "efekt-2.jpg"]
    brain.start("s2", A, START + 3 * MINUTE)
    for known in (brain, Brain(Storage(tmp_path))):
        assert known.result_file(game).read_bytes() == b"photo-2"
        assert known.result_file(known.current.game.id) is None
        assert known.state(START + 3 * MINUTE)["result"] is None
    with pytest.raises(UnknownPhoto):
        brain.result_folder("2020-01-01_1000", "photo-3")


def test_restart_keeps_the_state(brain, tmp_path):
    brain.start("s", A, START)
    act(brain, "click", "c1", START + SECOND)
    act(brain, "click", "c2", START + 2 * SECOND, B)
    act(brain, "undo", "u", START + 3 * SECOND)
    act(brain, "pause", "p", START + 4 * SECOND)
    now = START + MINUTE
    again = Brain(Storage(tmp_path))
    assert again.state(now) == brain.state(now)
    assert act(again, "click", "c2", now, B) is Outcome.DUPLICATE


def test_duplicate_is_not_written(brain, tmp_path):
    brain.start("s", A, START)
    act(brain, "click", "c", START + SECOND)
    act(brain, "click", "c", START + SECOND, now=START + MINUTE)
    assert len(lines(tmp_path, brain.current.game.id)) == 2


def test_time_from_the_device_is_kept_within_the_game(brain, tmp_path):
    brain.start("s", A, START)
    act(brain, "click", "early", START - MINUTE, now=START + SECOND)
    act(brain, "click", "future", START + 9 * MINUTE, now=START + 2 * SECOND)
    assert [e["at"] for e in lines(tmp_path, brain.current.game.id)[1:]] == [
        START,
        START + 2 * SECOND,
    ]


def test_forgotten_game_closes_at_its_deadline_even_after_a_restart(brain, tmp_path):
    brain.start("s", A, START)
    act(brain, "click", "c", START + MINUTE)
    assert not brain.tick(START + MINUTE + IDLE_LIMIT - 1)
    again = Brain(Storage(tmp_path))
    assert again.tick(START + 500 * MINUTE)
    assert not again.tick(START + 501 * MINUTE)
    assert again.state(START + 501 * MINUTE)["total_ms"] == MINUTE
    assert lines(tmp_path, again.current.game.id)[-1]["at"] == START + MINUTE + IDLE_LIMIT


def test_new_game_replaces_an_idle_one_and_late_clicks_reach_the_old(brain, tmp_path):
    brain.start("s1", A, START)
    old = brain.current.game.id
    act(brain, "click", "c1", START + MINUTE)
    brain.tick(START + 40 * MINUTE)
    assert brain.start("s2", B, START + 50 * MINUTE)
    new = brain.current.game.id
    later = START + 51 * MINUTE
    assert brain.act(old, "click", "c2", A, START + 2 * MINUTE, later) is Outcome.DONE
    assert brain.current.game.id == new
    assert brain.state(later)["count"] == 0
    assert [e["type"] for e in lines(tmp_path, old)] == [
        "start", "click", "idle", "finish", "click",
    ]  # fmt: skip


def test_newest_game_is_current_after_a_restart(brain, tmp_path):
    for i in range(12):
        brain.start(f"s{i}", A, START + i * SECOND)
        act(brain, "finish", f"f{i}", START + i * SECOND + 500)
    assert Brain(Storage(tmp_path)).current.game.id == "2026-12-26_1930-12"


def test_torn_last_line_is_skipped_and_never_rewritten(brain, tmp_path):
    brain.start("s", A, START)
    act(brain, "click", "c1", START + SECOND)
    path = tmp_path / "games" / brain.current.game.id / "events.jsonl"
    torn = path.read_bytes() + b'{"type": "click", "id": "c2", "dev'
    path.write_bytes(torn)
    again = Brain(Storage(tmp_path))
    assert again.state(START + MINUTE)["count"] == 1
    act(again, "click", "c3", START + 2 * SECOND)
    assert path.read_bytes().startswith(torn + b"\n")
    assert Brain(Storage(tmp_path)).state(START + MINUTE)["count"] == 2


@pytest.mark.parametrize("game", ["../secrets", "2026-12-26_1930/../..", "", "2020-01-01_0000"])
def test_unknown_game_is_ignored(brain, game):
    brain.start("s", A, START)
    assert brain.act(game, "click", "c", A, START, START) is Outcome.IGNORED


def test_players_cannot_send_internal_events(brain):
    brain.start("s", A, START)
    assert act(brain, "idle", "x", START + SECOND) is Outcome.IGNORED
    assert brain.state(START + SECOND)["status"] == "open"


def first_game():
    """194 pieces in 38 minutes: every third gap under 5 s, the shortest 0.4 s."""
    rng = random.Random(194)
    short = [400] + [rng.randint(500, 4900) for _ in range(64)]
    long = [rng.uniform(5, 60) ** 1.2 for _ in range(194 - 65)]
    scale = (38 * MINUTE - sum(short) - 5000 * len(long)) / sum(long)
    gaps = short + [round(5000 + value * scale) for value in long]
    rng.shuffle(gaps)
    gaps[-1] += 38 * MINUTE - sum(gaps)
    moments, at = [], START
    for gap in gaps:
        at += gap
        moments.append(at)
    return moments


def test_first_game(brain, tmp_path):
    moments = first_game()
    gaps = [b - a for a, b in zip([START, *moments], moments, strict=False)]
    assert (len(moments), min(gaps), moments[-1] - START) == (194, 400, 38 * MINUTE)
    assert sum(gap < 5000 for gap in gaps) >= 194 // 3

    rng = random.Random(4)
    people = ["ola", "jan", "ewa", "adam"]
    brain.start("s", people[0], START)
    waiting = []  # one phone keeps losing the network and sends its clicks later, some twice
    for number, at in enumerate(moments, 1):
        person = rng.choice(people)
        if person == "adam" and number < 190:
            waiting.append((f"c{number}", at))
        else:
            assert act(brain, "click", f"c{number}", at, person) is Outcome.DONE
        if len(waiting) == 3 or number == 194:
            for id, late in waiting:
                assert act(brain, "click", id, late, "adam", now=at) is Outcome.DONE
                assert act(brain, "click", id, late, "adam", now=at) is Outcome.DUPLICATE
            waiting = []

    end = brain.state(moments[-1])
    assert (end["count"], end["piece_ms"], end["total_ms"]) == (194, 0, 38 * MINUTE)
    assert len(lines(tmp_path, brain.current.game.id)) == 195
    assert Brain(Storage(tmp_path)).state(moments[-1] + 7000) == brain.state(moments[-1] + 7000)


# Photos


def upload(tmp_path, content=b"\xff\xd8\xff photo"):
    path = tmp_path / "upload.part"
    path.write_bytes(content)
    return path


def test_photo_is_saved_with_its_entry_and_survives_a_restart(brain, tmp_path):
    brain.start("s", A, START)
    game = brain.current.game.id
    act(brain, "click", "c", START + SECOND)
    request = brain.request_photo("click", START + 2500)
    folder = brain.photo_folder(game, request.number, B)
    folder.mkdir()
    brain.add_photo(
        game, 1, "p1", B, START + 2600, START + 3000, upload(tmp_path), width=3024, height=4032
    )
    assert (folder / "0001_z0001_kamera-1.jpg").read_bytes() == b"\xff\xd8\xff photo"
    entry = lines(tmp_path, game)[-1]
    assert entry["type"] == "photo"
    assert (entry["file"], entry["width"], entry["at"]) == (
        "0001_z0001_kamera-1.jpg", 3024, START + 2600,
    )  # fmt: skip

    again = Brain(Storage(tmp_path))
    assert again.state(START + MINUTE) == brain.state(START + MINUTE)
    assert again.state(START + MINUTE)["photos"] == 1
    assert again.photo_folder(game, 1, B) is None  # already there
    assert again.request_photo("idle", START + 23 * SECOND).number == 2


def test_photo_after_an_undo_does_not_replace_an_earlier_one(brain, tmp_path):
    brain.start("s", A, START)
    game = brain.current.game.id
    names = []
    for i, action in enumerate(["click", "undo", "click"]):
        now = START + (i + 1) * 3 * SECOND
        act(brain, action, f"a{i}", now)
        number = brain.request_photo("click", now + 1500).number
        brain.photo_folder(game, number, B).mkdir(exist_ok=True)
        brain.add_photo(game, number, f"p{i}", B, now + 1600, now + 1700, upload(tmp_path))
        names.append(lines(tmp_path, game)[-1]["file"])
    assert names == [
        "0001_z0001_kamera-1.jpg", "0000_z0002_kamera-1.jpg", "0001_z0003_kamera-1.jpg",
    ]  # fmt: skip


def test_photo_nobody_asked_for_is_refused(brain):
    brain.start("s", A, START)
    for game, number in [(brain.current.game.id, 1), ("2020-01-01_0000", 1), ("../x", 1)]:
        with pytest.raises(UnknownPhoto):
            brain.photo_folder(game, number, B)


def test_photos_do_not_change_the_game(brain):
    brain.start("s", A, START)
    act(brain, "click", "c", START + SECOND)
    before = brain.state(START + MINUTE)
    brain.request_photo("idle", START + 20 * SECOND)
    assert brain.state(START + MINUTE) == before
    assert brain.current.game.idle_deadline() == START + SECOND + IDLE_LIMIT


def test_game_belongs_to_the_puzzle_chosen_before_the_start(brain, tmp_path):
    brain.next_puzzle = "puzzle-cat"
    brain.start("s1", A, START)
    assert brain.state(START)["puzzle"] == "puzzle-cat"
    assert lines(tmp_path, brain.current.game.id)[0]["puzzle"] == "puzzle-cat"
    act(brain, "finish", "f1", START + SECOND)
    brain.start("s2", A, START + MINUTE)  # the choice was for one game
    assert brain.state(START)["puzzle"] is None
    assert "puzzle" not in lines(tmp_path, brain.current.game.id)[0]


def test_puzzle_of_an_ended_game(brain, tmp_path):
    brain.start("s1", A, START)
    first = brain.current.game.id
    act(brain, "click", "c1", START + SECOND)
    act(brain, "finish", "f1", START + MINUTE)
    assert brain.assign(first, "puzzle-cat", "p1", A, START + 2 * MINUTE)
    assert brain.assign(first, "puzzle-dog", "p1", A, START + 2 * MINUTE)  # sent again, so not used
    assert brain.state(START)["puzzle"] == "puzzle-cat"
    assert brain.assign(first, "puzzle-dog", "p2", A, START + 3 * MINUTE)  # corrected
    brain.start("s2", A, START + 4 * MINUTE)
    assert not brain.assign("2020-01-01_0000", "puzzle-cat", "p3", A, START)

    for one in (brain, Brain(Storage(tmp_path))):  # also after a restart
        [session] = one.sessions(START + 5 * MINUTE)["puzzle-dog"]
        assert (session.game, session.status, session.count) == (first, "finished", 1)
        assert session.total_ms == MINUTE


def test_sessions_follow_the_game_that_is_on(brain):
    brain.next_puzzle = "puzzle-cat"
    brain.start("s1", A, START)
    act(brain, "click", "c1", START + SECOND)
    [session] = brain.sessions(START + MINUTE)["puzzle-cat"]
    assert (session.status, session.count, session.total_ms) == ("open", 1, MINUTE)


def test_forgotten_game_counts_nowhere_but_stays_on_the_disk(brain, tmp_path):
    brain.next_puzzle = "puzzle-cat"
    brain.start("s1", A, START)
    game = brain.current.game.id
    act(brain, "click", "c1", START + SECOND)
    brain.discard(game, START + SECOND)  # it is on, so nothing happens
    assert brain.state(START)["count"] == 1
    brain.tick(START + IDLE_LIMIT + MINUTE)
    brain.discard(game, START + 2 * IDLE_LIMIT)
    brain.discard(game, START + 3 * IDLE_LIMIT)
    assert [e["type"] for e in lines(tmp_path, game)] == ["start", "click", "idle", "finish", "discard"]
    for one in (brain, Brain(Storage(tmp_path))):  # also after a restart
        assert one.state(START + 4 * IDLE_LIMIT) is None
        assert one.sessions(START + 4 * IDLE_LIMIT) == {}
    assert brain.start("s2", A, START + 5 * IDLE_LIMIT)
    assert brain.state(START + 5 * IDLE_LIMIT)["count"] == 0
    assert Brain(Storage(tmp_path)).sessions(START) == {}
