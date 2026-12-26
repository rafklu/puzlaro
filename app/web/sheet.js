/* Pages with longer texts: light pieces joined into a sheet, as large as the text needs. It takes
   the place of the big piece of the other screens. The buttons are pieces around it, in the same
   places and colours as everywhere:

     <button class="piece" data-place="bottomRight" data-tone="yellow">

   A big piece can lie above the sheet: data-place="big". */
import '/back.js';
import { SIZE, layoutFor, shapeAfter, sheetOutlines, shifted } from '/shape.js';
import { load } from '/store.js';

const SVG = 'http://www.w3.org/2000/svg';
const FADE = SIZE / 5; // as on the big button: a tenth of its two pieces
const SIDE_FADE = SIZE / 10; // shorter, to end before the text begins
const TALLEST_SCALE = 1.2;
const MOST_COLUMNS = 4;

const $ = id => document.getElementById(id);
const svg = $('backdrop');
const sheet = document.querySelector('main');
const text = $('text');
const shape = shapeAfter(load('pieces', 0)); // as on the screen from which we came
const pieces = [...document.querySelectorAll('.piece')].map(element => {
  const face = document.createElementNS(SVG, 'path');
  const seams = document.createElementNS(SVG, 'path');
  seams.setAttribute('class', 'seams');
  seams.setAttribute('stroke', 'url(#fade-big)');
  $('face').after(face, seams);
  return { element, face, seams };
});

/* Where a piece lies, counted from the top left piece of the sheet. */
function blockOf({ dataset: { place } }, columns, rows, lead) {
  const middle = columns / 2;
  if (place === 'big') return { column: middle - 1, row: -2, size: 2 };
  return {
    column: place.endsWith('Left') ? middle - 1 : middle, row: place.startsWith('top') ? -1 - lead : rows, size: 1,
  };
}

/* The same sizes as on the pieces of the other screens. */
function letters(element) {
  if (element.dataset.place === 'big') return 32;
  const words = element.textContent.trim().split(/\s+/);
  const longest = Math.max(...words.map(word => word.length));
  return longest > 7 ? 17 : 21;
}

function fit() {
  const screen = document.documentElement.clientWidth;
  const scale = Math.min(screen / 360, TALLEST_SCALE);
  const piece = scale * SIZE;
  // An even number, so that the pieces around are on both sides of the middle, as in the game.
  const columns = Math.min(MOST_COLUMNS, Math.max(2, 2 * Math.floor((screen - piece / 2) / piece / 2)));
  const shown = pieces.filter(({ element }) => !element.hidden);
  const lead = shown.some(({ element }) => element.dataset.place === 'big') ? 2 : 0;
  const below = shown.some(({ element }) => element.dataset.place.startsWith('bottom')) ? piece : 0;
  document.body.style.paddingTop = `${Math.max(0, layoutFor(screen, innerHeight).top * scale) + (1 + lead) * piece}px`;
  sheet.style.width = `${columns * piece}px`; // decides about the height of the text
  const rows = Math.ceil(text.offsetHeight / piece);
  sheet.style.height = `${rows * piece}px`;
  sheet.style.marginBottom = `${below}px`;

  const rest = parseFloat(getComputedStyle(document.body).paddingBottom);
  const height = Math.max(innerHeight, sheet.offsetTop + rows * piece + below + rest);
  svg.style.height = `${height}px`;
  const layout = {
    columns, rows,
    width: screen / scale, height: height / scale,
    left: sheet.offsetLeft / scale, top: sheet.offsetTop / scale,
  };
  svg.setAttribute('viewBox', `0 0 ${layout.width} ${layout.height}`);
  const blocks = shown.map(({ element }) => blockOf(element, columns, rows, lead));
  const d = sheetOutlines(shifted(shape, 1 - columns / 2, 1 + lead), layout, blocks);
  $('cut').setAttribute('d', d.around);
  $('face').setAttribute('d', d.face);
  for (const { face, seams } of pieces) { face.setAttribute('d', ''); seams.setAttribute('d', ''); }
  shown.forEach(({ element, face, seams }, i) => {
    const { column, row, size } = blocks[i];
    Object.assign(element.style, {
      left: `${sheet.offsetLeft + column * piece}px`, top: `${sheet.offsetTop + row * piece}px`,
      // The sides are for the tabs of the neighbours.
      width: `${size * piece}px`, height: `${size * piece}px`, padding: `0 ${piece * .16}px`, fontSize: `${letters(element) * scale}px`,
    });
    face.setAttribute('class', `face ${element.dataset.tone}`);
    face.setAttribute('d', d.faces[i]);
    seams.setAttribute('d', d.seams[i]);
    if (size === 2) {
      const [x, y] = [layout.left + (column + 1) * SIZE, layout.top + (row + 1) * SIZE];
      $('fade-big').setAttribute('gradientTransform', `translate(${x} ${y}) scale(${SIZE})`);
    }
  });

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
// A piece may appear, disappear or turn red while the page is open.
const watcher = new MutationObserver(fit);
for (const { element } of pieces) {
  watcher.observe(element, { attributes: true, attributeFilter: ['hidden', 'data-tone'], childList: true, characterData: true, subtree: true });
}
