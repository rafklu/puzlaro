import urllib.error
import urllib.request

import httpx
import pytest

from app import lookup

BOX = "8005125318131"
ask = lookup.ask  # the tests with a server replace it


def get(port, code):
    return httpx.get(f"http://localhost:{port}/barcodes/{code}")


def test_answer_is_passed_on_and_remembered(run_server, database):
    port = run_server()
    database[BOX] = {"title": "Wizard Workshop"}
    for _ in range(2):
        response = get(port, BOX)
        assert response.status_code == 200
        assert response.json()["items"] == [{"title": "Wizard Workshop"}]
    assert get(port, "5900511105568").json()["items"] == []  # nobody knows it
    assert database["asked"] == [BOX, "5900511105568"]


def test_american_code_is_the_same_number_in_the_longer_notation(run_server, database):
    port = run_server()
    assert get(port, "036000291452").status_code == 200
    assert database["asked"] == ["0036000291452"]


@pytest.mark.parametrize("code", ["8005125318132", "abc", "1", "80051253181310000", "8005125318131%26x=1"])
def test_only_barcodes_are_asked_about(run_server, database, code):
    port = run_server()
    assert get(port, code).status_code == 404
    assert database["asked"] == []


def test_failures_are_not_remembered(run_server, database):
    port = run_server()
    database[BOX] = lookup.LimitReached()
    assert get(port, BOX).status_code == 429
    database[BOX] = OSError("no internet")
    assert get(port, BOX).status_code == 502
    database[BOX] = {"title": "Wizard Workshop"}
    assert get(port, BOX).status_code == 200


def test_lookup_can_be_turned_off(run_server, database):
    port = run_server(ask_database=False)
    assert get(port, BOX).status_code == 404
    assert database["asked"] == []


def test_question_has_only_the_number(monkeypatch):
    seen = []

    def urlopen(request, timeout):
        seen.append((request.full_url, dict(request.headers)))
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(lookup.LimitReached):
        ask(BOX)
    assert seen == [(lookup.DATABASE + BOX, {"User-agent": "Puzlaro"})]
