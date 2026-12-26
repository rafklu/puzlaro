/* The screen as a jigsaw: a grid of equal square pieces with five places for content.

       column      0            1
   row 0       topLeft      topRight
   row 1       [ big: four pieces ]
   row 2       [ joined together  ]
   row 3       bottomLeft   bottomRight

   Orange pieces fill the rest and run off the screen. An edge is named by its cell:
   `h0,1` is the top of the cell in column 0, row 1, and `v0,1` is its left side.
   A shape is a function from the name of an edge to its form. It depends only on
   the number of pieces placed so far, so it is the same on every device and every screen, and
   it changes only when somebody places a piece or takes it back. */

export const SIZE = 150;
// The picture is at least this big, so that all five places fit on the screen.
const WIDTH = 360;
const HEIGHT = 640;

const RIM = ['h0,1', 'h1,1', 'v2,1', 'v2,2', 'h1,3', 'h0,3', 'v0,2', 'v0,1'];
const SEAMS = ['v1,1', 'v1,2', 'h0,2', 'h1,2'];
// So many sides of the big button turn over at least, so that a change is always visible.
const LEAST_TURNED = 4;
// Then the shapes come again from the first one, so that there is no need to count to thousands.
const ROUND = 1000;

export function layoutFor(screenWidth, screenHeight) {
  const scale = Math.min(screenWidth / WIDTH, screenHeight / HEIGHT);
  const width = screenWidth / scale;
  const height = screenHeight / scale;
  const [middle, centre] = [width / 2, height / 2];
  return { width, height, middle, centre, size: SIZE, left: middle - SIZE, top: centre - 2 * SIZE };
}

function randomFrom(text) {
  let seed = [...text].reduce((hash, c) => Math.imul(hash ^ c.charCodeAt(0), 16777619), 2166136261);
  return () => {
    seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

/* s: side of the tab, o: its shift along the edge, k: size, b and c: bends, l: lean. */
function freshEdge(random, side) {
  const between = (a, b) => a + random() * (b - a);
  return {
    s: side,
    o: between(-.06, .06),
    k: between(21, 24.5),
    b: between(-3.5, 3.5),
    c: between(-3.5, 3.5),
    l: between(-.25, .25),
  };
}

/* Remembers the results, because one edge is needed many times. */
function remembered(make) {
  const known = {};
  return name => (known[name] ??= make(name));
}

// Sides of the big button's tabs, piece by piece, to be sure that enough of them turn over.
const random = randomFrom('puzlaro');
const rims = [];
function rimAt(n) {
  while (rims.length <= n) {
    const last = rims.at(-1);
    const next = {};
    for (const name of RIM) {
      next[name] = last
        ? (random() < .6 ? -last[name] : last[name])
        : (random() < .5 ? 1 : -1);
    }
    if (last) {
      const shift = Math.floor(random() * RIM.length);
      const same = RIM.map((_, i) => RIM[(i + shift) % RIM.length])
        .filter(name => next[name] === last[name]);
      const missing = LEAST_TURNED - (RIM.length - same.length);
      for (const name of same.slice(0, Math.max(0, missing))) next[name] *= -1;
    }
    rims.push(next);
  }
  return rims[n];
}

/* The shape after so many pieces placed in all the games. */
export function shapeAfter(pieces) {
  const n = pieces % ROUND;
  return remembered(name => {
    const own = randomFrom(`${n} ${name}`);
    const side = own() < .5 ? 1 : -1;
    return freshEdge(own, rimAt(n)[name] ?? side);
  });
}

/* The same shape for a drawing whose cell 0,0 is somewhere else on the screen. */
export function shifted(shape, columns, rows) {
  return name => {
    const [column, row] = name.slice(1).split(',').map(Number);
    return shape(`${name[0]}${column + columns},${row + rows}`);
  };
}

function points([x1, y1, x2, y2], p) {
  const [ux, uy] = [(x2 - x1) / SIZE, (y2 - y1) / SIZE];
  const m = (.5 + p.o) * SIZE;
  const K = p.k;
  const s = p.s * K;
  const q = (a, b) => [x1 + ux * a + uy * b, y1 + uy * a - ux * b];
  const h = (a, b) => q(m + a * K + p.l * Math.abs(b * s), b * s);
  return [
    q(0, 0), q(m * .45, p.b), q(m - 1.1 * K, p.b), q(m - .62 * K, p.b * .4),
    h(-.2, 0), h(-.22, .16), h(-.32, .34), h(-.66, .8), h(-.4, 1.15), h(0, 1.15),
    h(.4, 1.15), h(.66, .8), h(.32, .34), h(.22, .16), h(.2, 0),
    q(m + .62 * K, p.c * .4), q(m + 1.1 * K, p.c), q(SIZE - (SIZE - m) * .45, p.c), q(SIZE, 0),
  ];
}

const pair = ([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`;

function curve(list) {
  let d = '';
  for (let i = 1; i < list.length; i += 3) {
    d += `C${pair(list[i])} ${pair(list[i + 1])} ${pair(list[i + 2])}`;
  }
  return d;
}

/* Draws edges of a grid whose cell 0,0 starts at `left`, `top`. */
function pencil(shape, left, top) {
  const edge = name => {
    const [column, row] = name.slice(1).split(',').map(Number);
    const [x, y] = [left + column * SIZE, top + row * SIZE];
    const line = name[0] === 'h' ? [x, y, x + SIZE, y] : [x, y, x, y + SIZE];
    return points(line, shape(name));
  };
  return {
    line: name => {
      const list = edge(name);
      return `M${pair(list[0])}${curve(list)}`;
    },
    /* Closed outline from edges in clockwise order; the bottom and left ones run backwards. */
    outline: (forward, backward) => {
      const first = edge(forward[0]);
      return `M${pair(first[0])}${curve(first)}`
        + forward.slice(1).map(name => curve(edge(name))).join('')
        + `${backward.map(name => curve(edge(name).reverse())).join('')}Z`;
    },
  };
}

/* All the lines on the screen, except for those that `isInside` a joined group of pieces. */
function linesAround({ width, height, left, top }, line, isInside) {
  let d = '';
  for (let column = Math.floor(-left / SIZE); column * SIZE < width - left; column += 1) {
    for (let row = Math.floor(-top / SIZE); row * SIZE < height - top; row += 1) {
      for (const name of [`h${column},${row}`, `v${column},${row}`]) {
        if (!isInside(name, column, row)) d += line(name);
      }
    }
  }
  return d;
}

export function outlines(shape, layout = layoutFor(WIDTH, HEIGHT)) {
  const { line, outline } = pencil(shape, layout.left, layout.top);
  const cell = (c, r) => outline([`h${c},${r}`, `v${c + 1},${r}`], [`h${c},${r + 1}`, `v${c},${r}`]);
  return {
    big: outline(RIM.slice(0, 4), RIM.slice(4)),
    seams: SEAMS.map(line).join(''),
    topLeft: cell(0, 0),
    topRight: cell(1, 0),
    bottomLeft: cell(0, 3),
    bottomRight: cell(1, 3),
    around: linesAround(layout, line, name => SEAMS.includes(name)),
  };
}

/* A block of 1 x 1 or 2 x 2 joined pieces: { column, row, size }. Its seams are the lines between
   the joined pieces. */
const seamsOf = ({ column: c, row: r, size }) => (size === 1 ? []
  : [`v${c + 1},${r}`, `v${c + 1},${r + 1}`, `h${c},${r + 1}`, `h${c + 1},${r + 1}`]);

function faceOf({ column: c, row: r, size }, outline) {
  const steps = [...Array(size).keys()];
  return outline(
    [...steps.map(i => `h${c + i},${r}`), ...steps.map(i => `v${c + size},${r + i}`)],
    [...steps.map(i => `h${c + i},${r + size}`).reverse(), ...steps.map(i => `v${c},${r + i}`).reverse()],
  );
}

/* Blocks on a board of any height. */
export function blocksOutlines(shape, layout, blocks) {
  const { line, outline } = pencil(shape, layout.left, layout.top);
  const inside = new Set(blocks.flatMap(seamsOf));
  return {
    faces: blocks.map(block => faceOf(block, outline)),
    seams: blocks.map(block => seamsOf(block).map(line).join('')),
    around: linesAround(layout, line, name => inside.has(name)),
  };
}

/* A sheet for longer texts: `columns` x `rows` pieces joined together, with `blocks` above and
   below it. The tabs at its sides always stick out, so that the whole width is left for the text. */
export function sheetOutlines(shape, layout, blocks) {
  const { columns, rows, left, top } = layout;
  const sided = name => {
    const edge = shape(name);
    const [column, row] = name.slice(1).split(',').map(Number);
    if (name[0] === 'h' || row < 0 || row >= rows) return edge;
    if (column === 0) return { ...edge, s: -1 };
    if (column === columns) return { ...edge, s: 1 };
    return edge;
  };
  const { line, outline } = pencil(sided, left, top);
  const across = [...Array(columns).keys()];
  const down = [...Array(rows).keys()];
  const seams = names => names.map(line).join('');
  const joined = new Set(blocks.flatMap(seamsOf));
  return {
    faces: blocks.map(block => faceOf(block, outline)),
    seams: blocks.map(block => seams(seamsOf(block))),
    face: outline(
      [...across.map(c => `h${c},0`), ...down.map(r => `v${columns},${r}`)],
      [...across.map(c => `h${c},${rows}`).reverse(), ...down.map(r => `v0,${r}`).reverse()],
    ),
    // Only the ends of the lines between the joined pieces are visible, at each side of the sheet.
    top: seams(across.slice(1).map(c => `v${c},0`)),
    bottom: seams(across.slice(1).map(c => `v${c},${rows - 1}`)),
    left: seams(down.slice(1).map(r => `h0,${r}`)),
    right: seams(down.slice(1).map(r => `h${columns - 1},${r}`)),
    around: linesAround(layout, line, (name, column, row) => joined.has(name) || (name[0] === 'h'
      ? column >= 0 && column < columns && row > 0 && row < rows
      : column > 0 && column < columns && row >= 0 && row < rows)),
  };
}

/* A shape on the way between two others. */
export function blend(from, to, v) {
  return remembered(name => {
    const [a, b] = [from(name), to(name)];
    return Object.fromEntries(Object.keys(b).map(key => [key, a[key] + (b[key] - a[key]) * v]));
  });
}
