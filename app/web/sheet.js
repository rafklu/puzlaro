/* Pages with longer texts: grey pieces joined into a sheet, as large as the text needs,
   on the grey side of the jigsaw. */
import { SIZE, shapesOf, sheetOutlines } from '/shape.js';

const FADE = SIZE / 5; // as on the big button: a tenth of its two pieces
const SIDE_FADE = SIZE / 10; // shorter, to end before the text begins
const TALLEST_SCALE = 1.2;
const MOST_COLUMNS = 3;

const $ = id => document.getElementById(id);
const svg = $('backdrop');
const sheet = document.querySelector('main');
const text = $('text');
const shape = shapesOf(location.pathname)(0);

function fit() {
  const screen = document.documentElement.clientWidth;
  const scale = Math.min(screen / 360, TALLEST_SCALE);
  const piece = scale * SIZE;
  const columns = Math.min(MOST_COLUMNS, Math.max(2, Math.floor((screen - piece / 2) / piece)));
  sheet.style.width = `${columns * piece}px`; // decides about the height of the text
  const rows = Math.ceil(text.offsetHeight / piece);
  sheet.style.height = `${rows * piece}px`;

  const below = parseFloat(getComputedStyle(document.body).paddingBottom);
  const height = Math.max(innerHeight, sheet.offsetTop + rows * piece + below);
  svg.style.height = `${height}px`;
  const layout = {
    columns, rows,
    width: screen / scale, height: height / scale,
    left: sheet.offsetLeft / scale, top: sheet.offsetTop / scale,
  };
  svg.setAttribute('viewBox', `0 0 ${layout.width} ${layout.height}`);
  const d = sheetOutlines(shape, layout);
  $('cut').setAttribute('d', d.around);
  $('face').setAttribute('d', d.face);

  const [right, bottom] = [layout.left + columns * SIZE, layout.top + rows * SIZE];
  const ends = {
    left: [layout.left, 0, layout.left + SIDE_FADE, 0], right: [right, 0, right - SIDE_FADE, 0],
    top: [0, layout.top, 0, layout.top + FADE], bottom: [0, bottom, 0, bottom - FADE],
  };
  for (const [side, [x1, y1, x2, y2]] of Object.entries(ends)) {
    $(`seams-${side}`).setAttribute('d', d[side]);
    for (const [name, value] of Object.entries({ x1, y1, x2, y2 })) $(`fade-${side}`).setAttribute(name, value);
  }
}

new ResizeObserver(fit).observe(text);
addEventListener('resize', fit);
