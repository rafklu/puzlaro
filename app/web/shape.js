/* The remote as a jigsaw: a grid of equal square pieces.

       column   0    1
   row 0       [U]  [G]      U  "Cofnij", in a pause "Zmień rolę";  G  in a pause the QR code
   row 1       [B]  [B]      B  the big button, made of four pieces
   row 2       [B]  [B]
   row 3       [F]  [P]      F  in a pause "Zakończ grę";  P  "Pauza" or "Wznów"

   Orange pieces fill the rest and run off the screen. An edge is named by its cell:
   `h0,1` is the top of the cell in column 0, row 1, and `v0,1` is its left side.
   Edges of our pieces depend only on the game and the piece number, so they are the
   same on every remote. Edges between the orange pieces never change. */

const SIZE = 150;
// The picture is at least this big, so that all our pieces fit on the screen.
const WIDTH = 360;
const HEIGHT = 640;

const RIM = ['h0,1', 'h1,1', 'v2,1', 'v2,2', 'h1,3', 'h0,3', 'v0,2', 'v0,1'];
const SEAMS = ['v1,1', 'v1,2', 'h0,2', 'h1,2'];
const CONTROLS = ['h0,0', 'v0,0', 'v1,0', 'v1,3', 'v2,3', 'h1,4'];
const MOVING = [...RIM, ...SEAMS, ...CONTROLS];
// So many sides of the big button turn over at least, so that a change is always visible.
const LEAST_TURNED = 4;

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

export function neighboursOf(game) {
  const known = {};
  return name => {
    if (!known[name]) {
      const random = randomFrom(`${game} ${name}`);
      known[name] = freshEdge(random, random() < .5 ? 1 : -1);
    }
    return known[name];
  };
}

export function shapesOf(game) {
  const random = randomFrom(game);
  const shapes = [];
  return n => {
    while (shapes.length <= n) {
      const last = shapes.at(-1);
      const next = {};
      for (const name of MOVING) {
        const side = last
          ? (random() < .6 ? -last[name].s : last[name].s)
          : (random() < .5 ? 1 : -1);
        next[name] = freshEdge(random, side);
      }
      if (last) {
        const shift = Math.floor(random() * RIM.length);
        const same = RIM.map((_, i) => RIM[(i + shift) % RIM.length])
          .filter(name => next[name].s === last[name].s);
        const missing = LEAST_TURNED - (RIM.length - same.length);
        for (const name of same.slice(0, Math.max(0, missing))) next[name].s *= -1;
      }
      shapes.push(next);
    }
    return shapes[n];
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

export function outlines(shape, layout = layoutFor(WIDTH, HEIGHT), neighbour = neighboursOf('')) {
  const { width, height, left, top } = layout;
  const edge = name => {
    const [column, row] = name.slice(1).split(',').map(Number);
    const [x, y] = [left + column * SIZE, top + row * SIZE];
    const line = name[0] === 'h' ? [x, y, x + SIZE, y] : [x, y, x, y + SIZE];
    return points(line, shape[name] ?? neighbour(name));
  };
  const line = name => {
    const list = edge(name);
    return `M${pair(list[0])}${curve(list)}`;
  };
  /* Closed outline from edges in clockwise order; the bottom and left ones run backwards. */
  const outline = (forward, backward) => {
    const first = edge(forward[0]);
    return `M${pair(first[0])}${curve(first)}`
      + forward.slice(1).map(name => curve(edge(name))).join('')
      + `${backward.map(name => curve(edge(name).reverse())).join('')}Z`;
  };
  let around = '';
  const columns = [Math.floor(-left / SIZE), Math.ceil((width - left) / SIZE)];
  const rows = [Math.floor(-top / SIZE), Math.ceil((height - top) / SIZE)];
  for (let column = columns[0]; column < columns[1]; column += 1) {
    for (let row = rows[0]; row < rows[1]; row += 1) {
      for (const name of [`h${column},${row}`, `v${column},${row}`]) {
        if (!SEAMS.includes(name)) around += line(name);
      }
    }
  }
  return {
    big: outline(RIM.slice(0, 4), RIM.slice(4)),
    seams: SEAMS.map(line).join(''),
    undo: outline(['h0,0', 'v1,0'], ['h0,1', 'v0,0']),
    guest: outline(['h1,0', 'v2,0'], ['h1,1', 'v1,0']),
    finish: outline(['h0,3', 'v1,3'], ['h0,4', 'v0,3']),
    pause: outline(['h1,3', 'v2,3'], ['h1,4', 'v1,3']),
    around,
  };
}

export function blend(from, to, v) {
  const result = {};
  for (const name of MOVING) {
    result[name] = {};
    for (const key in to[name]) {
      result[name][key] = from[name][key] + (to[name][key] - from[name][key]) * v;
    }
  }
  return result;
}
