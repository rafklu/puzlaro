"""The font comes from the server and has every character of the interface."""

import json
import re

import pytest

from app.texts import WEB

# Weights that the pages use, see app/web/base.css.
WEIGHTS = [400, 500]


@pytest.fixture
def page(run_server, browser):
    page = browser.new_page()
    page.goto(f"http://localhost:{run_server()}/")
    yield page
    page.close()


@pytest.mark.parametrize("weight", WEIGHTS)
def test_every_character_comes_from_our_font(page, weight):
    texts = json.loads((WEB / "i18n" / "pl.json").read_text(encoding="utf-8"))
    alphabet = "aąbcćdeęfghijklłmnńoóprsśtuwyzźż"
    characters = set("".join(texts.values())) | set(alphabet + alphabet.upper() + "0123456789:,.")
    page.evaluate(
        """async ([text, weight]) => {
            const sample = document.createElement('p');
            sample.id = 'sample';
            sample.style.fontWeight = weight;
            sample.textContent = text;
            document.body.append(sample);
            await document.fonts.load(`${weight} 20px Rubik`, text);
        }""",
        ["".join(sorted(characters)), weight],
    )
    client = page.context.new_cdp_session(page)
    client.send("DOM.enable")
    client.send("CSS.enable")
    root = client.send("DOM.getDocument")["root"]["nodeId"]
    node = client.send("DOM.querySelector", {"nodeId": root, "selector": "#sample"})["nodeId"]
    fonts = client.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
    assert fonts
    assert all(font["isCustomFont"] for font in fonts), fonts


def test_timer_does_not_move_when_digits_change(page):
    widths = page.evaluate(
        """async () => {
            await document.fonts.load('500 100px Rubik', '0');
            const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            document.getElementById('jigsaw').append(text);
            return [...'0123456789'].map(digit => {
                text.textContent = digit.repeat(4);
                return text.getComputedTextLength();
            });
        }"""
    )
    assert max(widths) - min(widths) < 0.1


def test_pages_use_only_the_weights_that_are_served():
    files = {path.name for path in (WEB / "fonts").glob("*.woff2")}
    assert files == {f"rubik-{s}-{w}-normal.woff2" for s in ("latin", "latin-ext") for w in WEIGHTS}
    assert (WEB / "fonts" / "rubik-OFL.txt").is_file()
    for path in WEB.glob("*.css"):
        used = re.findall(r"font-weight: (\w+)", path.read_text(encoding="utf-8"))
        assert set(map(int, used)) <= set(WEIGHTS), path.name
