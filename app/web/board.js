/* The jigsaw that fills the whole screen. It is the base of every mobile screen:
   a screen only says what lies on which piece (see screens.js), and the board draws it.
   Motion as in docs/remote-model.html. */
import { blend, layoutFor, outlines, shapesOf } from '/shape.js';

const SVG = 'http://www.w3.org/2000/svg';
const DURATION = 300;
const calm = matchMedia('(prefers-reduced-motion: reduce)');

// Middle of each place, counted in pieces from the centre of the screen.
const MIDDLES = {
  big: [0, 0], topLeft: [-.5, -1.5], topRight: [.5, -1.5], bottomLeft: [-.5, 1.5], bottomRight: [.5, 1.5],
};

export function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

/* Changes an attribute only when needed. `null` removes it. */
function set(element, name, value) {
  if (value === null || value === undefined) element.removeAttribute(name);
  else if (element.getAttribute(name) !== String(value)) element.setAttribute(name, value);
}

function create(tag, attributes = {}) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) set(element, name, value);
  return element;
}

export class Board {
  #svg;
  #items = new Map(); // piece identifier -> its elements and last description
  #layout = layoutFor(360, 640);
  #shapes = null;
  #game = null;
  #count = null;
  #shape = null;
  #outlines = null;
  #frame = 0;
  #open = false;

  constructor(svg) {
    this.#svg = svg;
    new ResizeObserver(() => this.#fit()).observe(svg);
  }

  /* game, count: decide about the shape of all the pieces, the same on every device.
     back:        shows the grey side of the board.
     pieces:      [{ id, place, tone, lines, image, label, press, disabled }]
       place      'big', 'topLeft', 'topRight', 'bottomLeft' or 'bottomRight'
       tone       'blue', 'yellow', 'red', 'back' (grey), 'hole' (a missing piece), 'none' (only
                  what lies on it) or 'window' (the big piece shows what is under the board)
       lines      [{ id, text, size, dy, dx, over }], from the middle of the piece to the baseline;
                  `over` is for text lying on the live picture
       image      { id, href, size, dy }, dy from the middle of the piece to the top edge
       press      what to do on a tap; a piece without it is not a button */
  show({ game, count, back = false, pieces }) {
    if (game !== this.#game) {
      this.#game = game;
      this.#shapes = shapesOf(game);
      this.#count = null;
    }
    if (count !== this.#count) {
      this.#count = count;
      this.#moveTo(this.#shapes(count));
    }
    this.#svg.classList.toggle('back', back);
    const shown = new Set(pieces.map(piece => piece.id));
    for (const [id, item] of this.#items) {
      item.group.toggleAttribute('hidden', !shown.has(id));
      if (!shown.has(id)) this.#clear(item); // the next screen may use the same names of texts
    }
    for (const piece of pieces) this.#update(piece);
    const open = pieces.some(piece => piece.tone === 'window');
    if (open !== this.#open) { this.#open = open; this.#cover(); }
  }

  /* The board itself, with a window cut out in the shape of the big piece when needed. */
  #cover() {
    if (!this.#outlines) return;
    const { width, height } = this.#layout;
    const all = `M0 0H${width}V${height}H0Z`;
    set(this.#svg.querySelector('.board'), 'd', this.#open ? all + this.#outlines.big : all);
  }

  #item({ id, place }) {
    let item = this.#items.get(id);
    if (item) return item;
    const group = create('g', { id });
    const face = create('path', { class: 'face' });
    group.append(face);
    item = { group, face, texts: [], piece: null };
    if (place === 'big') {
      item.seams = create('path', { class: 'seams', stroke: 'url(#fade)' });
      group.append(item.seams);
    }
    const press = () => { if (!item.piece.disabled) item.piece.press?.(); };
    group.addEventListener('click', press);
    group.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.repeat) { event.preventDefault(); press(); }
    });
    this.#svg.append(group);
    this.#items.set(id, item);
    return item;
  }

  #clear(item) {
    for (const text of item.texts) text.remove();
    item.texts = [];
    item.names = null;
  }

  #update(piece) {
    const item = this.#item(piece);
    item.piece = piece;
    const { group } = item;
    const { lines = [], image, press, disabled = false } = piece;
    set(group, 'class', `tone-${piece.tone}${disabled ? ' disabled' : ''}`);
    set(group, 'role', press ? 'button' : image ? 'img' : null);
    set(group, 'tabindex', press ? 0 : null);
    set(group, 'aria-disabled', press && disabled ? true : null);
    set(group, 'aria-label', piece.label);

    const names = lines.map(line => line.id ?? '').join();
    if (item.names !== names) {
      this.#clear(item);
      item.texts = lines.map(line => create('text', line.id ? { id: line.id } : {}));
      group.append(...item.texts);
      item.names = names;
    }
    lines.forEach((line, i) => {
      setText(item.texts[i], line.text);
      set(item.texts[i], 'font-size', line.size);
      set(item.texts[i], 'class', line.over ? 'over' : null);
    });
    if (image && !item.image) {
      item.image = create('image', { id: image.id });
      group.append(item.image);
    }
    item.image?.toggleAttribute('hidden', !image);
    if (image) for (const [name, value] of [['href', image.href], ['width', image.size], ['height', image.size]]) {
      set(item.image, name, value);
    }
    this.#arrange(item);
  }

  /* Puts the piece and everything on it in the right place. */
  #arrange({ piece, face, seams, texts, image }) {
    const { middle, centre, size } = this.#layout;
    const [column, row] = MIDDLES[piece.place];
    const [x, y] = [middle + column * size, centre + row * size];
    if (this.#outlines) {
      set(face, 'd', this.#outlines[piece.place]);
      if (seams) set(seams, 'd', this.#outlines.seams);
    }
    (piece.lines ?? []).forEach((line, i) => { set(texts[i], 'x', x + (line.dx ?? 0)); set(texts[i], 'y', y + line.dy); });
    if (piece.image) { set(image, 'x', x - piece.image.size / 2); set(image, 'y', y + piece.image.dy); }
  }

  #fit() {
    const { clientWidth, clientHeight } = this.#svg;
    if (!clientWidth || !clientHeight) return;
    const { width, height, middle, centre, size } = this.#layout = layoutFor(clientWidth, clientHeight);
    set(this.#svg, 'viewBox', `0 0 ${width} ${height}`);
    // The seams of the big piece are gone after a tenth of its width.
    set(this.#svg.querySelector('#fade'), 'gradientTransform', `translate(${middle} ${centre}) scale(${size})`);
    if (this.#shape) this.#draw(this.#shape);
  }

  #moveTo(target) {
    cancelAnimationFrame(this.#frame);
    const from = this.#shape;
    if (!from || calm.matches || document.hidden) { this.#draw(target); return; }
    const started = performance.now();
    const step = now => {
      const u = Math.max(0, Math.min(1, (now - started) / DURATION));
      this.#draw(u < 1 ? blend(from, target, 1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2) : target);
      if (u < 1) this.#frame = requestAnimationFrame(step);
    };
    this.#frame = requestAnimationFrame(step);
  }

  #draw(shape) {
    this.#shape = shape;
    this.#outlines = outlines(shape, this.#layout);
    set(this.#svg.querySelector('#cut'), 'd', this.#outlines.around);
    this.#cover();
    for (const item of this.#items.values()) {
      if (item.piece && !item.group.hasAttribute('hidden')) this.#arrange(item);
    }
  }
}
