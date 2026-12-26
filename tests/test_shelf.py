import pytest

from app.shelf import Session, checked, in_order, progress

DAY = 24 * 3600 * 1000


def session(day, count, status="finished"):
    return Session(f"game-{day}", day * DAY, status, count, 3600 * 1000)


def summary(size, *sessions, solved_at=None):
    result = progress(size, solved_at, sessions)
    return result["state"], result["placed"], result["times"]


def test_new_puzzle_waits_on_the_shelf():
    assert summary(1000) == ("todo", 0, 0)


def test_puzzle_solved_over_several_evenings():
    assert summary(1000, session(1, 412)) == ("now", 412, 0)
    assert summary(1000, session(1, 412), session(2, 300)) == ("now", 712, 0)
    assert summary(1000, session(1, 412), session(2, 300), session(5, 288)) == ("done", 0, 1)


def test_a_few_missed_clicks_do_not_matter():
    assert summary(1000, session(1, 950)) == ("done", 0, 1)
    assert summary(1000, session(1, 949)) == ("now", 949, 0)


def test_game_that_has_not_ended_is_in_progress():
    assert summary(500, session(1, 500, "open")) == ("now", 500, 0)
    assert summary(500, session(1, 0, "open")) == ("now", 0, 0)
    assert summary(500, session(1, 120, "idle")) == ("now", 120, 0)


def test_ended_game_without_clicks_changes_nothing():
    assert summary(500, session(1, 0)) == ("todo", 0, 0)
    assert summary(500, session(1, 500), session(2, 0)) == ("done", 0, 1)


def test_solving_again_counts_from_the_beginning():
    assert summary(500, session(1, 500), session(9, 80)) == ("now", 80, 1)
    assert summary(500, session(1, 500), session(9, 80), session(10, 420)) == ("done", 0, 2)


def test_order_of_games_does_not_matter():
    assert summary(500, session(9, 80), session(1, 500)) == ("now", 80, 1)


def test_solved_before_we_had_the_app():
    assert summary(500, solved_at=3 * DAY) == ("done", 0, 1)


def test_marking_as_solved_closes_the_games_so_far():
    assert summary(1000, session(1, 700), solved_at=2 * DAY) == ("done", 0, 1)
    assert summary(1000, session(1, 700), session(5, 30), solved_at=2 * DAY) == ("now", 30, 1)
    assert summary(1000, session(1, 700, "idle"), solved_at=2 * DAY) == ("done", 0, 1)
    # It was solved anyway, so this is not another time.
    assert summary(1000, session(1, 1000), solved_at=2 * DAY) == ("done", 0, 1)


def test_without_the_number_of_pieces_only_a_person_can_say_that_it_is_solved():
    assert summary(None, session(1, 700)) == ("now", 700, 0)
    assert summary(None, session(1, 700), solved_at=2 * DAY) == ("done", 0, 1)


def test_attempt_is_what_came_after_the_last_success():
    games = [session(1, 500), session(9, 80), session(10, 20)]
    assert progress(500, None, games)["attempt"] == ["game-9", "game-10"]
    assert progress(500, None, games[:1])["attempt"] == []
    assert progress(500, 9 * DAY + 1, games)["attempt"] == ["game-10"]


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("5901234123457", "5901234123457"), ("590 1234 123457", "5901234123457"), ("96385074", "96385074"),
        ("036000291452", "0036000291452"), ("", None), (None, None),
    ],
)  # fmt: skip
def test_barcode(typed, kept):
    assert checked({"ean": typed}) == {"ean": kept}


@pytest.mark.parametrize("wrong", ["5901234123458", "5901234", "59012341234570", "abcdefgh", "٥٩٠١٢٣٤١٢٣٤٥٧", 5901234123457])
def test_mistyped_barcode_is_refused(wrong):
    with pytest.raises(ValueError):
        checked({"ean": wrong})


def test_order_on_the_shelf():
    def puzzle(id, state, used_at, given=False):
        return {"id": id, "state": state, "used_at": used_at, "given": given}

    shelf = [
        puzzle("solved", "done", 50),
        puzzle("given", "todo", 99, given=True),
        puzzle("old", "todo", 10),
        puzzle("new", "todo", 20),
        puzzle("started", "now", 5),
        puzzle("solved lately", "done", 60),
    ]
    assert [p["id"] for p in in_order(shelf)] == ["started", "new", "old", "solved lately", "solved", "given"]


def test_details_are_checked():
    given = {"name": "  Kot  na oknie ", "size": 500, "missing": 1, "note": "a\nb", "given": True, "x": 1}
    assert checked(given) == {"name": "Kot na oknie", "size": 500, "missing": 1, "note": "a\nb", "given": True}
    assert checked({"size": None, "solved_at": 5}) == {"size": None, "solved_at": 5}
    assert checked({}) == {}


@pytest.mark.parametrize(
    "wrong",
    [
        {"size": 0}, {"size": 100_001}, {"size": "500"}, {"size": True}, {"size": 1.5}, {"missing": -1},
        {"name": 5}, {"name": "x" * 61}, {"note": "x" * 501}, {"given": 1}, {"solved_at": "now"},
    ],
)  # fmt: skip
def test_wrong_details_are_refused(wrong):
    with pytest.raises(ValueError):
        checked(wrong)
