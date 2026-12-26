import itertools

import pytest

from app.game import IDLE_LIMIT, Event, Game, Outcome

SECOND = 1000
MINUTE = 60 * SECOND
A, B = "phone-a", "phone-b"


class Table:
    """A game with a hand-driven clock."""

    def __init__(self):
        self.game = Game("test")
        self.ids = itertools.count(1)
        self.log = []
        self.do("start", 0)

    def do(self, kind, at, device=A, id=None, received=None):
        event = Event(kind, id or f"e{next(self.ids)}", device, at, received or at)
        self.log.append(event)
        return self.game.apply(event)

    def replayed(self):
        game = Game("test")
        for event in self.log:
            game.apply(event)
        return game


@pytest.fixture
def table():
    return Table()


def test_new_game_is_open_and_empty(table):
    state = table.game.state(5 * SECOND)
    assert state == {
        "game": "test",
        "status": "open",
        "paused": False,
        "count": 0,
        "piece_ms": 5 * SECOND,
        "total_ms": 5 * SECOND,
    }


def test_click_counts_and_restarts_the_piece_timer(table):
    assert table.do("click", 10 * SECOND) is Outcome.DONE
    state = table.game.state(13 * SECOND)
    assert (state["count"], state["piece_ms"], state["total_ms"]) == (1, 3000, 13000)


def test_repeated_event_changes_nothing(table):
    table.do("click", 1000, id="same")
    assert table.do("click", 1000, id="same") is Outcome.DUPLICATE
    assert table.game.count == 1


def test_undo_removes_the_last_click_of_this_device_only(table):
    table.do("click", 1000, A)
    table.do("click", 2000, B)
    assert table.do("undo", 3000, A) is Outcome.DONE
    assert table.game.count == 1
    assert table.do("undo", 4000, A) is Outcome.IGNORED
    assert table.game.count == 1
    assert table.do("undo", 5000, B) is Outcome.DONE
    assert table.game.count == 0


def test_undo_restores_the_previous_piece_timer(table):
    table.do("click", 10 * SECOND)
    table.do("click", 30 * SECOND)
    table.do("undo", 32 * SECOND)
    assert table.game.state(35 * SECOND)["piece_ms"] == 25 * SECOND


def test_undo_of_the_first_click_goes_back_to_the_start(table):
    table.do("click", 10 * SECOND)
    table.do("undo", 11 * SECOND)
    assert table.game.state(12 * SECOND)["piece_ms"] == 12 * SECOND


def test_repeated_undo_removes_one_click(table):
    table.do("click", 1000)
    table.do("click", 2000)
    table.do("undo", 3000, id="u")
    table.do("undo", 3000, id="u")
    assert table.game.count == 1


def test_pause_stops_both_timers(table):
    table.do("click", 10 * SECOND)
    table.do("pause", 15 * SECOND, B)
    state = table.game.state(100 * SECOND)
    assert (state["paused"], state["piece_ms"], state["total_ms"]) == (True, 5000, 15000)
    table.do("resume", 100 * SECOND)
    state = table.game.state(101 * SECOND)
    assert (state["paused"], state["piece_ms"], state["total_ms"]) == (False, 6000, 16000)


def test_second_pause_and_second_resume_do_nothing(table):
    table.do("pause", 10 * SECOND, A)
    assert table.do("pause", 12 * SECOND, B) is Outcome.IGNORED
    table.do("resume", 20 * SECOND, A)
    assert table.do("resume", 25 * SECOND, B) is Outcome.IGNORED
    assert table.game.state(30 * SECOND)["total_ms"] == 20 * SECOND


def test_click_that_crossed_with_a_pause_still_counts(table):
    """Someone placed a piece just as another remote paused. No piece may be lost."""
    table.do("pause", 10 * SECOND, B)
    assert table.do("click", 10 * SECOND + 200, A) is Outcome.DONE
    assert table.game.count == 1
    assert table.game.paused


def test_late_clicks_count_but_do_not_move_the_timer_back(table):
    table.do("click", 60 * SECOND, B)
    for at in (20, 30, 40):
        table.do("click", at * SECOND, A, received=70 * SECOND)
    state = table.game.state(70 * SECOND)
    assert (state["count"], state["piece_ms"]) == (4, 10 * SECOND)


def test_late_pause_does_not_stop_a_game_that_went_on(table):
    table.do("click", 60 * SECOND, B)
    assert table.do("pause", 30 * SECOND, A, received=70 * SECOND) is Outcome.IGNORED
    assert not table.game.paused


def test_late_pause_of_a_lonely_phone_applies_from_its_own_time(table):
    table.do("click", 10 * SECOND, received=60 * SECOND)
    table.do("pause", 20 * SECOND, received=60 * SECOND)
    assert table.game.state(60 * SECOND)["total_ms"] == 20 * SECOND


# Automatic closing


def test_game_without_clicks_never_closes_by_itself(table):
    assert table.game.idle_deadline() is None


def test_idle_deadline_is_30_minutes_after_the_last_click(table):
    table.do("click", 5 * MINUTE)
    assert table.game.idle_deadline() == 5 * MINUTE + IDLE_LIMIT


def test_closing_excludes_the_waiting_time(table):
    table.do("click", 5 * MINUTE)
    table.do("idle", 5 * MINUTE + IDLE_LIMIT)
    state = table.game.state(300 * MINUTE)
    assert state["status"] == "idle"
    assert state["total_ms"] == 5 * MINUTE
    assert table.game.idle_deadline() is None


def test_next_click_reopens_and_counts(table):
    table.do("click", 5 * MINUTE)
    table.do("idle", 35 * MINUTE)
    assert table.do("click", 100 * MINUTE, B) is Outcome.DONE
    state = table.game.state(101 * MINUTE)
    assert (state["status"], state["count"]) == ("open", 2)
    assert state["total_ms"] == 6 * MINUTE
    assert table.game.idle_deadline() == 130 * MINUTE


def test_resume_reopens_without_counting(table):
    table.do("click", 5 * MINUTE)
    table.do("idle", 35 * MINUTE)
    assert table.do("resume", 100 * MINUTE) is Outcome.DONE
    state = table.game.state(102 * MINUTE)
    assert (state["status"], state["count"], state["total_ms"]) == ("open", 1, 7 * MINUTE)
    assert table.game.idle_deadline() == 130 * MINUTE


def test_forgotten_pause_also_closes_and_stays_a_pause(table):
    table.do("click", 5 * MINUTE)
    table.do("pause", 6 * MINUTE)
    assert table.game.idle_deadline() == 35 * MINUTE
    table.do("idle", 35 * MINUTE)
    state = table.game.state(90 * MINUTE)
    assert (state["status"], state["paused"], state["total_ms"]) == ("idle", True, 6 * MINUTE)
    table.do("resume", 100 * MINUTE)
    state = table.game.state(101 * MINUTE)
    assert (state["status"], state["paused"], state["total_ms"]) == ("open", False, 7 * MINUTE)


def test_late_click_shows_that_the_game_was_not_idle(table):
    """The only remote was offline: the brain closed the game, but people played on."""
    table.do("click", 5 * MINUTE)
    table.do("idle", 35 * MINUTE)
    table.do("click", 20 * MINUTE, received=41 * MINUTE)
    table.do("click", 40 * MINUTE, received=41 * MINUTE)
    state = table.game.state(41 * MINUTE)
    assert (state["status"], state["count"], state["total_ms"]) == ("open", 3, 41 * MINUTE)


# Ending


def test_finished_game_keeps_its_time_and_accepts_only_late_events(table):
    table.do("click", 1 * MINUTE)
    assert table.do("finish", 2 * MINUTE) is Outcome.DONE
    assert table.do("click", 90 * SECOND, B, received=5 * MINUTE) is Outcome.DONE
    assert table.do("click", 3 * MINUTE, B) is Outcome.IGNORED
    assert table.do("resume", 3 * MINUTE) is Outcome.IGNORED
    state = table.game.state(10 * MINUTE)
    assert (state["status"], state["count"], state["total_ms"]) == ("finished", 2, 2 * MINUTE)


def test_finish_after_idle_does_not_add_the_waiting_time(table):
    table.do("click", 5 * MINUTE)
    table.do("idle", 35 * MINUTE)
    table.do("finish", 60 * MINUTE)
    assert table.game.state(70 * MINUTE)["total_ms"] == 5 * MINUTE


def test_unknown_event_is_ignored(table):
    assert table.do("photo", 1000) is Outcome.IGNORED


def test_replay_gives_the_same_state(table):
    table.do("click", 1 * MINUTE, A, id="x")
    table.do("click", 2 * MINUTE, B)
    table.do("click", 1 * MINUTE, A, id="x")
    table.do("pause", 3 * MINUTE)
    table.do("resume", 4 * MINUTE)
    table.do("undo", 5 * MINUTE, A)
    table.do("idle", 32 * MINUTE)
    table.do("click", 50 * MINUTE, A)
    now = 51 * MINUTE
    assert table.replayed().state(now) == table.game.state(now)


# Statistics


def test_statistics_need_two_pieces(table):
    table.do("click", 10 * SECOND)
    assert table.game.stats(20 * SECOND) is None


def test_statistics_count_play_time_only(table):
    table.do("click", 10 * SECOND)
    table.do("click", 12 * SECOND, B)
    table.do("pause", 20 * SECOND)
    table.do("resume", 20 * MINUTE)
    table.do("click", 20 * MINUTE + 10 * SECOND)  # 18 s of play after the previous one
    stats = table.game.stats(20 * MINUTE + 30 * SECOND)
    assert stats == {
        "average_ms": 10 * SECOND,
        "fastest_ms": 2 * SECOND,
        "longest_ms": 18 * SECOND,
        "recent": 3,
    }


def test_recent_pieces_are_those_from_the_last_ten_minutes(table):
    for minute in (1, 2, 11, 12, 13):
        table.do("click", minute * MINUTE)
    assert table.game.stats(12 * MINUTE + 30 * SECOND)["recent"] >= 2
    assert table.game.stats(21 * MINUTE + 30 * SECOND)["recent"] == 2
