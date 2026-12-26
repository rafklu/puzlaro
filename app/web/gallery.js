/* The collection: a jigsaw as long as needed, which scrolls. Every puzzle lies on four joined
   pieces. The buttons are in the same places as on the other screens. */
import { Cover } from '/cover.js';
import { SIZE, blocksOutlines, layoutFor, shapeAfter, shifted } from '/shape.js';
import { create, pressable, set } from '/svg.js';

const COLUMNS = { topLeft: -1, topRight: 0 }; // counted from the middle

export class Gallery {
  #svg;
  #drawn = '';
  #placed = null;
  #reshape = null; // gives the pieces on the screen another shape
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
     and a `cover` for every puzzle. `placed`: decides about the shape, as on the board. */
  show(pieces, placed) {
    const width = document.documentElement.clientWidth;
    // The bar of the browser comes and goes while scrolling. That must not move the pieces.
    if (this.#screen?.width !== width) this.#screen = { width, height: innerHeight };
    const looks = JSON.stringify([this.#screen, pieces]);
    if (looks !== this.#drawn) this.#draw(pieces);
    else if (placed === this.#placed) return;
    this.#drawn = looks;
    this.#placed = placed;
    this.#reshape(shapeAfter(placed));
    this.#loadNear();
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

    set(this.#svg, 'viewBox', `0 0 ${layout.width} ${layout.height}`);
    this.#svg.style.height = `${layout.height * width / layout.width}px`;
    const board = create('path', { class: 'board', d: `M0 0H${layout.width}V${layout.height}H0Z` });
    const cut = create('path', { class: 'cut' });
    const groups = pieces.map((piece, i) => {
      const { column, row, size } = blocks[i];
      const [x, y] = [column + size / 2, row + size / 2].map(n => n * SIZE);
      return this.#piece(piece, layout.left + x, layout.top + y);
    });
    // The elements stay, because somebody may be pressing one just now.
    this.#reshape = shape => {
      const { around, faces, seams } = blocksOutlines(shifted(shape, 1 - across, 0), layout, blocks);
      set(cut, 'd', around);
      groups.forEach((group, i) => group.reshape(faces[i], seams[i]));
    };
    this.#svg.replaceChildren(board, cut, ...groups);
    this.#waiting = groups.filter(group => group.load);
  }

  #piece({ id, tone, label, press, lines = [], cover }, x, y) {
    // The board under the collection keeps its own buttons, hidden, with their names.
    const group = create('g', { id: cover ? id : `list-${id}`, class: `tone-${tone}`, 'aria-label': label });
    const face = create('path', { class: 'face' });
    group.append(face);
    group.reshape = outline => set(face, 'd', outline);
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
      group.load = () => { drawn.show(cover); };
      const fade = create('radialGradient', { id: `${id}-fade`, gradientUnits: 'userSpaceOnUse', cx: x, cy: y, r: SIZE });
      fade.append(create('stop', { offset: .8, 'stop-color': '#fff', 'stop-opacity': 0 }), create('stop', { offset: 1, 'stop-color': '#fff' }));
      const joints = create('path', { class: 'seams', stroke: `url(#${id}-fade)` });
      group.append(fade, joints);
      group.reshape = (outline, seams) => {
        set(face, 'd', outline);
        set(joints, 'd', seams);
        drawn.place(x, y, outline);
      };
    }
    return group;
  }
}
