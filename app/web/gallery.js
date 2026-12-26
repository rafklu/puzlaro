/* The collection: a jigsaw as long as needed, which scrolls. Every puzzle lies on four joined
   pieces. The buttons are in the same places as on the other screens. */
import { Cover } from '/cover.js';
import { SIZE, blocksOutlines, layoutFor, shapesOf } from '/shape.js';
import { create, pressable, set } from '/svg.js';

const COLUMNS = { topLeft: -1, topRight: 0 }; // counted from the middle

export class Gallery {
  #svg;
  #drawn = '';
  #screen = null;
  #waiting = []; // puzzles whose photos have not been needed yet

  constructor(svg) {
    this.#svg = svg;
    addEventListener('scroll', () => this.#loadNear(), { passive: true });
  }

  /* Photos up to one screen away. An IntersectionObserver would do the same, but not every
     browser watches parts of a drawing. */
  #loadNear() {
    this.#waiting = this.#waiting.filter(group => {
      const { top, bottom } = group.getBoundingClientRect();
      const near = top < 2 * innerHeight && bottom > -innerHeight;
      if (near) group.load();
      return !near;
    });
  }

  /* pieces: as for the board, but only in places 'topLeft' and 'topRight', and with place 'item'
     and a `cover` for every puzzle. */
  show(pieces) {
    const width = document.documentElement.clientWidth;
    // The bar of the browser comes and goes while scrolling. That must not move the pieces.
    if (this.#screen?.width !== width) this.#screen = { width, height: innerHeight };
    const looks = JSON.stringify([this.#screen, pieces]);
    if (looks === this.#drawn) return;
    this.#drawn = looks;
    this.#draw(pieces);
  }

  #draw(pieces) {
    const { width, height: screenHeight } = this.#screen;
    const base = layoutFor(width, screenHeight);
    const items = pieces.filter(piece => piece.place === 'item');
    const fitting = Math.max(1, Math.floor((base.width - SIZE * .4) / (2 * SIZE)));
    const across = Math.max(1, Math.min(fitting, items.length));
    const rows = 1 + Math.ceil(items.length / across) * 2;
    const layout = {
      width: base.width, left: base.middle - across * SIZE, top: base.top,
      height: Math.max(base.height, base.top + rows * SIZE + SIZE / 2),
    };
    let next = 0;
    const blocks = pieces.map(piece => {
      if (piece.place !== 'item') return { column: across + COLUMNS[piece.place], row: 0, size: 1 };
      const at = next;
      next += 1;
      return { column: at % across * 2, row: 1 + Math.floor(at / across) * 2, size: 2 };
    });
    const { around, faces, seams } = blocksOutlines(shapesOf('shelf')(0), layout, blocks);

    set(this.#svg, 'viewBox', `0 0 ${layout.width} ${layout.height}`);
    this.#svg.style.height = `${layout.height * width / layout.width}px`;
    const board = create('path', { class: 'board', d: `M0 0H${layout.width}V${layout.height}H0Z` });
    const groups = pieces.map((piece, i) => {
      const { column, row, size } = blocks[i];
      const [x, y] = [column + size / 2, row + size / 2].map(n => n * SIZE);
      return this.#piece(piece, layout.left + x, layout.top + y, faces[i], seams[i]);
    });
    this.#svg.replaceChildren(board, create('path', { class: 'cut', d: around }), ...groups);
    this.#waiting = groups.filter(group => group.load);
    this.#loadNear();
  }

  #piece({ id, tone, label, press, lines = [], cover }, x, y, outline, seams) {
    // The board under the collection keeps its own buttons, hidden, with their names.
    const group = create('g', { id: cover ? id : `list-${id}`, class: `tone-${tone}`, 'aria-label': label });
    group.append(create('path', { class: 'face', d: outline }));
    if (press) {
      set(group, 'role', 'button');
      set(group, 'tabindex', 0);
      pressable(group, press);
    }
    for (const line of lines) {
      const text = create('text', { x, y: y + line.dy, 'font-size': line.size });
      text.textContent = line.text;
      group.append(text);
    }
    if (cover) {
      const drawn = new Cover(group);
      // Photos far below the screen wait until somebody scrolls near them.
      drawn.show({ ...cover, href: null });
      drawn.place(x, y, outline);
      group.load = () => { drawn.show(cover); };
      const fade = create('radialGradient', { id: `${id}-fade`, gradientUnits: 'userSpaceOnUse', cx: x, cy: y, r: SIZE });
      fade.append(create('stop', { offset: .8, 'stop-color': '#fff', 'stop-opacity': 0 }), create('stop', { offset: 1, 'stop-color': '#fff' }));
      group.append(fade, create('path', { class: 'seams', d: seams, stroke: `url(#${id}-fade)` }));
    }
    return group;
  }
}
