"""Makes docs/markers.pdf, the page with four markers for the corners of the mat.

    uv run python docs/markers.py

Every marker is a Micro QR code with one number, which the camera page reads (app/web/markers.js).
"""

import base64
import io
from pathlib import Path

import segno
from playwright.sync_api import Error, sync_playwright

NUMBERS = ["73501", "73502", "73503", "73504"]  # clockwise from the top left corner of the picture
NAMES = ["1. Lewy górny róg", "2. Prawy górny róg", "3. Prawy dolny róg", "4. Lewy dolny róg"]
MODULE = 4  # millimetres. The code has 11 of them in a row

PAGE = """<!DOCTYPE html><html lang="pl"><meta charset="utf-8"><title>Puzlaro: znaczniki na rogi maty</title>
<style>
@page { size: A4; margin: 0 }
body { margin: 0; padding: 14mm 20mm; font: 10.5pt/1.45 "Segoe UI", system-ui, sans-serif; color: #000 }
h1 { margin: 0 0 3mm; font-size: 17pt } ol { margin: 0 0 6mm; padding-left: 6mm }
.cards { display: grid; grid-template-columns: 85mm 85mm; border: dashed #888; border-width: .3mm 0 0 .3mm; width: 170mm }
.card { box-sizing: border-box; height: 82mm; border: dashed #888; border-width: 0 .3mm .3mm 0; display: grid; place-content: center; justify-items: center; gap: 1mm }
.card img { width: SIDEmm; height: SIDEmm } .up { color: #555 } b { font-size: 11.5pt } .small { color: #333; font-size: 9.5pt }
</style>
<h1>Puzlaro: znaczniki na rogi maty</h1>
<ol>
<li>Wydrukuj tę stronę na zwykłym białym papierze, czarnym tuszem, w skali 100%.</li>
<li>Wytnij cztery karty po przerywanych liniach. Zostaw biały margines wokół czarnych kwadratów.</li>
<li>Połóż każdą kartę na jej rogu maty, na zewnątrz układanki, strzałką w górę. Przyklej taśmą, ale nie zaklejaj czarnego kwadratu błyszczącą taśmą.</li>
<li>Na telefonie z kamerą wybierz "Jestem kamerą". Ustaw go tak, żeby napisał "Widzę 4 z 4 znaczników".</li>
</ol>
<div class="cards">CARDS</div>
<p class="small">Góra to ta strona stołu, po której jest góra obrazka. W trakcie gry nie przesuwaj kart ani maty. Jeśli ktoś potrąci kamerę, nic się nie stanie, byle znowu widziała wszystkie cztery.</p>
</html>"""


def card(number: str, name: str) -> str:
    picture = io.BytesIO()
    code = segno.make(number, micro=True)
    assert code.designator == "M1"  # the fewest and therefore the biggest squares
    code.save(picture, kind="svg", border=2, light="#fff", omitsize=True, xmldecl=False)
    source = base64.b64encode(picture.getvalue()).decode()
    return f'<div class="card"><span class="up">góra ↑</span><img src="data:image/svg+xml;base64,{source}"><b>{name}</b></div>'


def page() -> str:
    order = [0, 1, 3, 2]  # on the paper as on the table
    cards = "".join(card(NUMBERS[i], NAMES[i]) for i in order)
    return PAGE.replace("SIDE", str(15 * MODULE)).replace("CARDS", cards)


def main() -> None:
    with sync_playwright() as playwright:
        for channel in (None, "chrome", "msedge"):
            try:
                browser = playwright.chromium.launch(channel=channel)
                break
            except Error:
                continue
        else:
            raise SystemExit("no Chromium, Chrome or Edge")
        sheet = browser.new_page()
        sheet.set_content(page())
        sheet.pdf(path=Path(__file__).with_suffix(".pdf"), prefer_css_page_size=True)
        browser.close()


if __name__ == "__main__":
    main()
