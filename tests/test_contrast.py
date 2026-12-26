"""Every text can be read: its contrast with what lies under it is high enough.

The limits come from WCAG 2.2: 4.5 for texts, 3 for a button that does not work at the moment.
"""

import pytest
from test_screens import EXPECTED, PIECES, PUZZLE, SCREENS, STATES

ENOUGH = 4.5
ENOUGH_WHEN_DISABLED = 3

CONTRAST = """
const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
const rgb = colour => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = colour;
    canvas.fillRect(0, 0, 1, 1);
    return [...canvas.getImageData(0, 0, 1, 1).data].map(value => value / 255);
};
const light = ([r, g, b]) => [r, g, b]
    .map(value => (value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4))
    .reduce((sum, value, i) => sum + value * [.2126, .7152, .0722][i], 0);
window.contrast = (text, under, opacity = 1) => {
    const back = rgb(under);
    const front = rgb(text).map((value, i) => value * opacity + back[i] * (1 - opacity));
    const [a, b] = [light(front), light(back)].sort((x, y) => y - x);
    return (a + .05) / (b + .05);
};
"""

# Every text of the jigsaw with its contrast. Text over the live picture has a dark outline.
ON_PIECES = f"""async ([name, given, state]) => {{
    const pieces = ({PIECES})(await import('/screens.js'), name, given, state);
    const svg = document.getElementById('jigsaw');
    svg.querySelectorAll(':scope > g').forEach(group => group.remove());
    new (await import('/board.js')).Board(svg).show({{
        game: 'g', count: 5, back: pieces.some(piece => piece.tone === 'back'), pieces,
    }});
    const style = element => getComputedStyle(element);
    return [...svg.querySelectorAll('g:not([hidden]) > text')].map(text => {{
        const group = text.parentNode;
        const bare = group.classList.contains('tone-none');
        const bar = text.parentNode.querySelector(':scope > g > .band');
        // Under the tint nothing is lighter than the tint itself.
        const tint = group.querySelector('.tint:not([hidden])');
        const under = tint ? style(tint).fill : bar ? style(bar).fill : text.classList.contains('over') ? style(text).stroke
            : style(bare ? svg.querySelector('.board') : group.querySelector('.face')).fill;
        return {{
            text: text.textContent,
            disabled: group.classList.contains('disabled'),
            contrast: contrast(style(text).fill, under, Number(style(text).opacity)),
        }};
    }});
}}"""

# Every text of an ordinary page. Where nothing is painted, the grey sheet lies under it.
ON_A_PAGE = """() => [...document.querySelectorAll('#text *, .piece')]
    .filter(element => [...element.childNodes].some(node => node.nodeType === 3 && node.data.trim()))
    .map(element => {
        let under = element;
        while (under && getComputedStyle(under).backgroundColor === 'rgba(0, 0, 0, 0)') under = under.parentElement;
        const tone = { back: 'back', yellow: 'yellow', blue: 'blue', red: 'red' }[element.dataset.tone];
        const sheet = getComputedStyle(tone ? document.querySelector(`.face.${tone}`) : document.getElementById('face')).fill;
        const colour = under && under !== document.documentElement ? getComputedStyle(under).backgroundColor : sheet;
        return { text: element.textContent, disabled: false, contrast: contrast(getComputedStyle(element).color, colour) };
    })"""


@pytest.fixture(scope="module")
def port(tmp_path_factory):
    from conftest import Runner

    runner = Runner(tmp_path_factory.mktemp("contrast"))
    yield runner()
    runner.stop()


@pytest.fixture(scope="module")
def board(browser, port):
    page = browser.new_page()
    page.add_init_script(CONTRAST)
    page.route("**/app.js", lambda route: route.fulfill(body="", content_type="text/javascript"))
    page.goto(f"http://localhost:{port}/")
    yield page
    page.close()


def check(texts):
    assert texts
    weak = {
        text["text"]: round(text["contrast"], 1)
        for text in texts
        if text["contrast"] < (ENOUGH_WHEN_DISABLED if text["disabled"] else ENOUGH)
    }
    assert weak == {}


@pytest.mark.parametrize(
    ("screen", "state"),
    [(screen, state) for screen in EXPECTED for state in EXPECTED[screen] if screen != "shelf"],
)
def test_texts_on_pieces(board, screen, state):
    for function, given in SCREENS[screen]:
        check(board.evaluate(ON_PIECES, [function, given, STATES[state]]))


@pytest.mark.parametrize("change", [{"state": "todo"}, {"state": "done"}, {"given": True}, {"size": None}, {"box": None}])
@pytest.mark.parametrize("function", ["card", "details"])
def test_texts_about_every_kind_of_puzzle(board, function, change):
    """The collection draws the same covers as the card."""
    check(board.evaluate(ON_PIECES, [function, {"puzzle": PUZZLE | change}, {"view": None}]))


@pytest.mark.parametrize("screen", ["remote", "camera", "display"])
def test_other_texts_on_pieces(board, screen):
    for given in (
        {"sure": True},
        {"keys": True},
        {"mode": "stats"},
        {"mode": "code"},
        {"camera": {"working": False, "problem": "refused"}},
        {"invitation": {"url": None, "code": None, "editable": True}},
    ):
        for state in ({}, {"paused": True}):
            check(board.evaluate(ON_PIECES, [screen, {"counts": True, **given}, state]))


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("path", ["trust.html", "address.html", "puzzle.html?id=puzzle-cat"])
def test_texts_on_pages(browser, port, path, scheme):
    page = browser.new_page(color_scheme=scheme)
    page.request.put(f"http://localhost:{port}/puzzles/puzzle-cat", data={"size": 500})
    page.add_init_script(CONTRAST)
    page.goto(f"http://localhost:{port}/{path}")
    page.wait_for_function("document.querySelector('h1').textContent !== '' && document.querySelector('.face.back')")
    if "puzzle" in path:
        page.click("#remove")
        page.wait_for_selector(".face.red", state="attached")
    check(page.evaluate(ON_A_PAGE))
    page.close()
