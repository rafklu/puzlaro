"""The markers in the corners of the mat, in Chromium with a drawn mat. Says nothing about real phones."""

import base64
import importlib.util
import io
import json
import re
import shutil
from pathlib import Path

import pytest
import segno
from playwright.sync_api import expect
from test_app_browser import count, events, start, view

ROOT = Path(__file__).parent.parent


def printed():
    spec = importlib.util.spec_from_file_location("make_markers", ROOT / "docs" / "markers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.NUMBERS


def picture(number):
    file = io.BytesIO()
    segno.make(number, micro=True).save(file, kind="png", border=2, scale=8)
    return "data:image/png;base64," + base64.b64encode(file.getvalue()).decode()


# A camera that sees a mat with `window.corners` in the first corners.
CAMERA = """
const mat = Object.assign(document.createElement('canvas'), { width: 1920, height: 1080 });
const pen = mat.getContext('2d');
const places = [[200, 80], [1600, 80], [1600, 880], [200, 880]];
const pictures = SOURCES.map(source => Object.assign(new Image(), { src: source }));
window.corners = 4;
setInterval(() => {
    pen.fillStyle = '#998';
    pen.fillRect(0, 0, 1920, 1080);
    pictures.slice(0, window.corners).forEach((one, i) => pen.drawImage(one, ...places[i]));
}, 50);
navigator.mediaDevices.getUserMedia = async () => mat.captureStream(20);
"""


@pytest.fixture(scope="module")
def script():
    return CAMERA.replace("SOURCES", json.dumps([picture(number) for number in printed()]))


def test_page_to_print_has_the_numbers_that_the_app_knows():
    known = (ROOT / "app" / "web" / "markers.js").read_text(encoding="utf-8")
    assert re.findall(r"'(\d{5})'", known) == printed()


def test_camera_says_how_many_markers_it_sees(run_server, open_device, tmp_path, script):
    port = run_server()
    camera, remote = open_device(port, script=script), open_device(port)
    camera.click("#join-camera")
    view(camera, "ready")
    expect(camera.locator("#markers")).to_have_text("Widzę 4 z 4 znaczników", timeout=10_000)
    camera.evaluate("corners = 3")
    expect(camera.locator("#markers")).to_have_text("Widzę 3 z 4 znaczników", timeout=10_000)
    start(remote)
    view(camera, "camera")
    expect(camera.locator("#photos")).to_have_text("1 zdjęcie, znaczniki 3 z 4", timeout=10_000)
    camera.evaluate("corners = 4")
    remote.click("#big")
    count(camera, "1 element")
    expect(camera.locator("#photos")).to_have_text("2 zdjęcia", timeout=10_000)
    first, second = [event["markers"] for event in events(tmp_path) if event["type"] == "photo"]
    assert sorted(first) == ["1", "2", "3"] and sorted(second) == ["1", "2", "3", "4"]
    for corner, (x, y) in {"1": (260, 140), "3": (1660, 940)}.items():
        points = second[corner]
        assert abs(sum(points[::2]) / 4 - x) < 8 and abs(sum(points[1::2]) / 4 - y) < 8


def test_nothing_about_markers_for_those_who_do_not_use_them(run_server, open_device, tmp_path, script):
    port = run_server()
    camera = open_device(port, script=script + "window.corners = 0;")
    camera.click("#join-camera")
    view(camera, "ready")
    camera.wait_for_timeout(5000)
    expect(camera.locator("#cameras")).to_have_text("1 kamera")
    expect(camera.locator("#markers")).to_have_count(0)


def test_full_disk_stops_the_photos_but_not_the_game(run_server, open_device, tmp_path, script, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda folder: shutil._ntuple_diskusage(100, 100, 0))
    port = run_server()
    camera, remote = open_device(port, script=script), open_device(port)
    remote.click("#join-remote")
    camera.click("#join-camera")
    for device in (camera, remote):
        expect(device.locator("#space")).to_have_text("Mało miejsca na zdjęcia", timeout=10_000)
    remote.wait_for_timeout(600)
    remote.click("#big")
    view(remote, "remote")
    remote.wait_for_timeout(600)
    remote.click("#big")
    count(camera, "1 element")
    camera.wait_for_timeout(2500)
    expect(camera.locator("#photos")).to_have_text("0 zdjęć")  # and none waits
    assert [event["type"] for event in events(tmp_path)].count("click") == 1
