"""The shelf over HTTP, on real files."""

import json

import httpx
import pytest

from app.brain import Brain
from app.puzzles import Puzzles
from app.storage import Storage

START = 1_798_313_400_000
MINUTE = 60_000
CAT, DOG = "puzzle-cat", "puzzle-dog"
JPEG = b"\xff\xd8\xff" + b"box" * 1000


@pytest.fixture
def web(run_server):
    with httpx.Client(base_url=f"http://localhost:{run_server()}") as client:
        yield client


def shelf(web):
    return {puzzle["id"]: puzzle for puzzle in web.get("/shelf").json()["puzzles"]}


def test_adding_a_puzzle_with_a_photo(web, tmp_path):
    assert shelf(web) == {}
    for _ in range(2):  # sent again after a lost answer
        assert web.put(f"/puzzles/{CAT}", json={"size": 500}).status_code == 204
        assert web.post(f"/puzzles/{CAT}/box", content=JPEG).status_code == 204
    [cat] = shelf(web).values()
    assert (cat["size"], cat["name"], cat["state"], cat["times"], cat["games"]) == (500, "", "todo", 0, [])
    photo = web.get(f"/puzzles/{CAT}/box.jpg?v={cat['box']}")
    assert (photo.content, photo.headers["content-type"]) == (JPEG, "image/jpeg")
    assert "immutable" in photo.headers["cache-control"]
    assert sorted(p.name for p in (tmp_path / "puzzles" / CAT).iterdir()) == ["box.jpg", "puzzle.json"]


def test_changing_details_leaves_the_others(web, tmp_path):
    web.put(f"/puzzles/{CAT}", json={"size": 500, "name": "Kot"})
    web.put(f"/puzzles/{CAT}", json={"missing": 2})
    cat = shelf(web)[CAT]
    assert (cat["size"], cat["name"], cat["missing"]) == (500, "Kot", 2)
    saved = json.loads((tmp_path / "puzzles" / CAT / "puzzle.json").read_text(encoding="utf-8"))
    assert saved["format"] == 1 and saved["name"] == "Kot" and saved["added_at"] > 0


def test_nonsense_is_refused(web):
    assert web.put(f"/puzzles/{CAT}", json={"size": -5}).status_code == 422
    assert web.put(f"/puzzles/{CAT}", content=b"[1]").status_code == 400
    assert web.put("/puzzles/..%2F..%2Fcerts", json={"size": 5}).status_code in (404, 405, 422)
    assert web.put("/puzzles/a.b.c.d.e", json={"size": 5}).status_code == 422
    assert web.post(f"/puzzles/{CAT}/box", content=JPEG).status_code == 404
    web.put(f"/puzzles/{CAT}", json={"size": 5})
    assert web.post(f"/puzzles/{CAT}/box", content=b"<svg>").status_code == 415
    assert web.get(f"/puzzles/{CAT}/box.jpg").status_code == 404
    assert web.put("/next-puzzle", json={"puzzle": DOG}).status_code == 404
    assert web.put("/games/2020-01-01_0000/puzzle", json={"puzzle": CAT, "id": "x" * 10}).status_code == 404


def test_another_website_cannot_change_the_shelf(web):
    stranger = {"Origin": "https://example.com"}
    assert web.put(f"/puzzles/{CAT}", json={"size": 5}, headers=stranger).status_code == 403
    assert web.delete(f"/puzzles/{CAT}", headers=stranger).status_code == 403


def test_removed_puzzle_can_be_found_on_disk(web, tmp_path):
    web.put(f"/puzzles/{CAT}", json={"size": 500})
    web.put("/next-puzzle", json={"puzzle": CAT})
    for _ in range(2):
        assert web.delete(f"/puzzles/{CAT}").status_code == 204
    assert shelf(web) == {}
    [aside] = (tmp_path / "puzzles" / ".removed").iterdir()
    assert (aside / "puzzle.json").is_file()


def test_games_make_the_progress(tmp_path):
    now = START
    brain = Brain(Storage(tmp_path))
    puzzles = Puzzles(brain, lambda: now)
    puzzles.save(CAT, {"size": 4, "name": "Kot"})
    puzzles.save(DOG, {"size": 100})
    brain.next_puzzle = CAT
    assert puzzles.describe(CAT) == {"id": CAT, "name": "Kot", "size": 4, "box": None, "placed": 0}
    brain.start("start-01", "phone-a", now)
    game = brain.current.game.id
    for number in range(4):
        now += MINUTE
        brain.act(game, "click", f"click-0{number}", "phone-a", now, now)
    [cat, dog] = puzzles.shelf()
    assert (cat["id"], cat["state"], cat["placed"], dog["state"]) == (CAT, "now", 4, "todo")
    brain.act(game, "finish", "finish-1", "phone-a", now, now)

    for one in (puzzles, Puzzles(Brain(Storage(tmp_path)), lambda: now)):  # also after a restart
        [dog, cat] = one.shelf()
        assert (cat["state"], cat["placed"], cat["times"], cat["used_at"]) == ("done", 0, 1, START)
        [played] = cat["games"]
        assert (played["game"], played["count"], played["total_ms"]) == (game, 4, 4 * MINUTE)


def test_damaged_files_do_not_stop_the_app(tmp_path):
    for name, text in ((CAT, "{"), (DOG, '{"size": "many", "name": "Pies", "added_at": 5}')):
        folder = tmp_path / "puzzles" / name
        folder.mkdir(parents=True)
        (folder / "puzzle.json").write_text(text, encoding="utf-8")
    [dog] = Puzzles(Brain(Storage(tmp_path)), lambda: START).shelf()
    assert (dog["name"], dog["size"], dog["added_at"]) == ("Pies", None, 5)


def play(brain, puzzle, clicks, now):
    brain.next_puzzle = puzzle
    brain.start(f"start-{now}", "phone-a", now)
    for number in range(clicks):
        brain.act(brain.current.game.id, "click", f"click-{now}-{number}", "phone-a", now + number, now + number)
    return brain.current.game.id


def test_counting_from_zero(tmp_path):
    now = START
    brain = Brain(Storage(tmp_path))
    puzzles = Puzzles(brain, lambda: now)
    puzzles.save(CAT, {"size": 4})

    def result():
        [cat] = Puzzles(Brain(Storage(tmp_path)), lambda: now).shelf()
        assert [cat] == puzzles.shelf()
        return cat["state"], cat["placed"], cat["times"], len(cat["games"])

    for clicks in (4, 1, 2):  # solved once, then two games of the next attempt
        now += MINUTE
        game = play(brain, CAT, clicks, now)
        assert not puzzles.reset(CAT)  # the game is on
        now += MINUTE
        brain.act(game, "finish", f"finish-{now}", "phone-a", now, now)
    assert result() == ("now", 3, 1, 3)
    assert puzzles.reset(CAT)
    assert result() == ("done", 0, 1, 1)  # the first time was not a mistake
    assert brain.state(now) is None
    assert puzzles.reset(CAT)
    assert result() == ("todo", 0, 0, 0)
    puzzles.save(CAT, {"solved_at": now})
    assert result() == ("done", 0, 1, 0)
    assert puzzles.reset(CAT)
    assert result() == ("todo", 0, 0, 0)
    assert len(list((tmp_path / "games").glob("*/events.jsonl"))) == 3


def test_reset_over_http(web):
    assert web.post(f"/puzzles/{CAT}/reset").status_code == 404
    web.put(f"/puzzles/{CAT}", json={"solved_at": START, "ean": "036000291452"})
    assert (shelf(web)[CAT]["state"], shelf(web)[CAT]["ean"]) == ("done", "0036000291452")
    assert web.post(f"/puzzles/{CAT}/reset").status_code == 204
    assert (shelf(web)[CAT]["state"], shelf(web)[CAT]["ean"]) == ("todo", "0036000291452")


def test_unfinished_puzzle_goes_on_by_itself(tmp_path):
    now = START
    brain = Brain(Storage(tmp_path))
    puzzles = Puzzles(brain, lambda: now)
    puzzles.save(CAT, {"size": 4})
    puzzles.save(DOG, {"size": 4})

    def one_game(clicks, puzzle=None):
        nonlocal now
        now += MINUTE
        if puzzle:
            brain.next_puzzle = puzzle
        brain.start(f"start-{now}", "phone-a", now)
        game = brain.current.game.id
        for number in range(clicks):
            brain.act(game, "click", f"click-{now}-{number}", "phone-a", now, now)
        assert brain.next_puzzle is None  # while a game is on
        now += MINUTE
        brain.act(game, "finish", f"finish-{now}", "phone-a", now, now)
        return brain.current.puzzle

    assert brain.next_puzzle is None
    assert one_game(1, CAT) == CAT
    restarted = Brain(Storage(tmp_path))
    assert (brain.next_puzzle, restarted.next_puzzle) == (CAT, None)
    Puzzles(restarted, lambda: now)
    assert restarted.next_puzzle == CAT
    assert puzzles.describe(CAT)["placed"] == 1
    assert one_game(1) == CAT
    brain.next_puzzle = None  # "Cofnij wybór"
    assert brain.next_puzzle is None
    assert one_game(2) is None
    assert brain.next_puzzle is None  # the last game was about something else
    assert one_game(2, CAT) == CAT
    assert brain.next_puzzle is None  # solved
    assert one_game(1, DOG) == DOG
    puzzles.save(DOG, {"given": True})
    assert brain.next_puzzle is None
    puzzles.save(DOG, {"given": False})
    assert brain.next_puzzle == DOG
    puzzles.reset(DOG)
    assert brain.next_puzzle is None
