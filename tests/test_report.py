import json

import pytest

from app import report


def log(*entries):
    return [{"type": type, "at": at * 1000, **more} for type, at, more in entries]


FOUR = {str(corner): [0] * 8 for corner in range(1, 5)}


def photo(number, at, markers=FOUR):
    return [("take_photo", at, {"number": number}), ("photo", at, {"number": number, "markers": markers})]


def test_summary_of_a_game():
    records = log(
        ("start", 0, {}), *photo(1, 0), ("click", 5, {}), *photo(2, 7), ("click", 20, {}),
        ("take_photo", 22, {"number": 3}),  # lost
        *photo(4, 40, {"1": [0] * 8}), ("undo", 41, {}), ("pause", 45, {}), *photo(5, 46),
        ("resume", 500, {}), *photo(6, 501), ("finish", 510, {}),
    )  # fmt: skip
    assert report.summary(records) == {"pieces": 1, "asked": 6, "taken": 5, "seen": 4, "gap_ms": 33_000}


@pytest.mark.parametrize(
    ("asked", "taken", "seen", "expected"),
    [(0, 0, 0, "noPhotos"), (100, 90, 90, "fewPhotos"), (100, 100, 80, "fewMarkers"), (100, 96, 90, "good")],
)
def test_verdict(asked, taken, seen, expected):
    assert report.verdict({"asked": asked, "taken": taken, "seen": seen}) == f"report.{expected}"


def test_last_game_with_photos(tmp_path, monkeypatch, capsys):
    for name, records in (
        ("2026-12-26_1930", [("start", 0, {}), *photo(1, 1), ("finish", 9, {})]),
        ("2026-12-27_1930", [("start", 100, {}), ("finish", 109, {})]),
    ):
        folder = tmp_path / "games" / name
        folder.mkdir(parents=True)
        lines = [json.dumps({"id": f"event-{i}", "device": "device-a", "received": 0, **record})
                 for i, record in enumerate(log(*records))]  # fmt: skip
        (folder / "events.jsonl").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["report"])
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    report.main()
    printed = capsys.readouterr().out
    assert "2026-12-26_1930" in printed and "Ta gra nadaje się do analizy." in printed
