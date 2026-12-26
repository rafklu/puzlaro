/* Shapes of the jigsaw edges, as in docs/remote-model.html. A shape depends only on
   the game and the piece number, so it is the same on every remote. */

// Smallest and largest tab of each edge.
const TABS = {
  T: [34, 41], R: [34, 41], L: [34, 41], A: [21, 26], B: [21, 26], V: [17, 22], D: [34, 41],
};
const NAMES = Object.keys(TABS);
const MODEL = ['T', 'R', 'L', 'A', 'B', 'V']; // drawn in this order in the model

// The pieces never change their proportions. The whole picture is at least WIDTH x HEIGHT.
const WIDTH = 360;
const HEIGHT = 690;
const MARGIN = 54;
const PIECE = { width: 252, height: 330 };
const BETWEEN = 170; // the orange piece between the big one and the controls
const CONTROL = { width: 180, height: 136, tallest: 190 };

/* Places the three pieces on a screen of any proportions. What is left is filled
   with neighbouring pieces, which run off the screen like in a real jigsaw. */
export function layoutFor(screenWidth, screenHeight) {
  const tall = screenHeight * WIDTH >= screenWidth * HEIGHT;
  const width = tall ? WIDTH : HEIGHT * screenWidth / screenHeight;
  const height = tall ? WIDTH * screenHeight / screenWidth : HEIGHT;
  const spare = height - HEIGHT;
  const top = MARGIN + Math.max(0, spare - (CONTROL.tallest - CONTROL.height));
  const bottom = top + PIECE.height;
  const controls = bottom + BETWEEN;
  const middle = width / 2;
  const left = middle - PIECE.width / 2;
  const right = middle + PIECE.width / 2;
  // A narrow strip beside the controls would look like a mistake, so they reach the edge.
  const gap = middle - CONTROL.width;
  const outer = gap < 40 ? null : { left: gap, right: width - gap };
  const [start, end] = outer ? [outer.left, outer.right] : [0, width];
  return {
    width, height, top, bottom, controls, left, right, middle, outer, start, end,
    centre: (top + bottom) / 2,
    // Edge: x1, y1, x2, y2, normal x, normal y.
    edges: {
      T: [left, top, right, top, 0, -1],
      R: [right, top, right, bottom, 1, 0],
      L: [left, top, left, bottom, -1, 0],
      D: [left, bottom, right, bottom, 0, 1],
      A: [left, controls, middle, controls, 0, 1],
      B: [middle, controls, right, controls, 0, 1],
      V: [middle, controls, middle, height, 1, 0],
    },
  };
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

/* The order of random draws is part of the shape: do not rearrange. */
function freshEdge(random, name, side) {
  const between = (a, b) => a + random() * (b - a);
  return {
    s: side,
    o: name === 'R' || name === 'L'
      ? (random() < .5 ? between(-.29, -.23) : between(.22, .27))
      : between(-.12, .12),
    k: between(...TABS[name]),
    b: between(-7, 7),
    c: between(-7, 7),
    l: between(-.3, .3),
  };
}

/* Edges between the neighbouring pieces. They stay still during the whole game. */
export function neighboursOf(game) {
  return (name, key) => {
    const random = randomFrom(`${game} ${key}`);
    return freshEdge(random, name, random() < .5 ? 1 : -1);
  };
}

export function shapesOf(game) {
  const random = randomFrom(game);
  const fresh = (name, side) => freshEdge(random, name, side);
  // The bottom of the big piece is not in the model, so it has draws of its own.
  const below = randomFrom(`${game} D`);
  const shapes = [];
  return n => {
    while (shapes.length <= n) {
      const last = shapes.at(-1);
      const next = {};
      for (const name of MODEL) {
        const side = last
          ? (random() < .6 ? -last[name].s : last[name].s)
          : (random() < .5 ? 1 : -1);
        next[name] = fresh(name, side);
      }
      if (last) {
        // At least two sides of the big piece turn over, so that a change is always visible.
        const shift = Math.floor(random() * 3);
        const sides = ['T', 'R', 'L'].map((_, i, all) => all[(i + shift) % 3]);
        if (sides.filter(name => next[name].s !== last[name].s).length < 2) {
          for (const name of sides.slice(0, 2)) next[name].s = -last[name].s;
        }
      }
      const turn = below() < .6 ? -1 : 1;
      next.D = freshEdge(below, 'D', last ? last.D.s * turn : turn);
      shapes.push(next);
    }
    return shapes[n];
  };
}

function points([x1, y1, x2, y2, nx, ny], p) {
  const L = Math.hypot(x2 - x1, y2 - y1);
  const [ux, uy] = [(x2 - x1) / L, (y2 - y1) / L];
  const m = (.5 + p.o) * L;
  const K = p.k;
  const s = p.s * K;
  const q = (a, b) => [x1 + ux * a + nx * b, y1 + uy * a + ny * b];
  const h = (a, b) => q(m + a * K + p.l * Math.abs(b * s), b * s);
  return [
    q(0, 0), q(m * .45, p.b), q(m - 1.1 * K, p.b), q(m - .62 * K, p.b * .4),
    h(-.2, 0), h(-.22, .16), h(-.32, .34), h(-.66, .8), h(-.4, 1.15), h(0, 1.15),
    h(.4, 1.15), h(.66, .8), h(.32, .34), h(.22, .16), h(.2, 0),
    q(m + .62 * K, p.c * .4), q(m + 1.1 * K, p.c), q(L - (L - m) * .45, p.c), q(L, 0),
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

/* Lines of the jigsaw around the three pieces, as far as the screen reaches. */
function surroundings(layout, neighbour) {
  const { width, height, top, bottom, controls, left, right, outer } = layout;
  let d = '';
  const line = (name, key, ...edge) => {
    const list = points(edge, neighbour(name, key));
    d += `M${pair(list[0])}${curve(list)}`;
  };
  const { width: w, height: h } = PIECE;
  for (let row = 0; top - row * h > 0; row += 1) {
    const y = top - row * h;
    for (let column = 0; right + column * w < width; column += 1) {
      line('T', `h${row}r${column}`, right + column * w, y, right + (column + 1) * w, y, 0, -1);
      line('T', `h${row}l${column}`, left - (column + 1) * w, y, left - column * w, y, 0, -1);
      line('R', `v${row}r${column}`, right + column * w, y - h, right + column * w, y, 1, 0);
      line('L', `v${row}l${column}`, left - column * w, y - h, left - column * w, y, -1, 0);
    }
    if (row) line('T', `h${row}`, left, y, right, y, 0, -1);
  }
  for (let column = 1; right + column * w < width; column += 1) {
    line('R', `mr${column}`, right + column * w, top, right + column * w, bottom, 1, 0);
    line('L', `ml${column}`, left - column * w, top, left - column * w, bottom, -1, 0);
  }
  // The row between the big piece and the controls.
  for (let column = 0; right + column * w < width; column += 1) {
    const [near, far] = [column * w, (column + 1) * w];
    line('A', `nr${column}`, right + near, bottom, right + near, controls, 1, 0);
    line('A', `nl${column}`, left - near, bottom, left - near, controls, -1, 0);
    line('T', `kr${column}`, right + near, bottom, right + far, bottom, 0, -1);
    line('T', `kl${column}`, left - far, bottom, left - near, bottom, 0, -1);
  }
  if (outer) {
    for (let column = 0; outer.right + column * w < width; column += 1) {
      const [near, far] = [column * w, (column + 1) * w];
      line('T', `br${column}`, outer.right + near, controls, outer.right + far, controls, 0, -1);
      line('T', `bl${column}`, outer.left - far, controls, outer.left - near, controls, 0, -1);
      if (column) {
        line('V', `cr${column}`, outer.right + near, controls, outer.right + near, height, 1, 0);
        line('V', `cl${column}`, outer.left - near, controls, outer.left - near, height, 1, 0);
      }
    }
  }
  return d;
}

export function outlines(shape, layout = layoutFor(WIDTH, HEIGHT), neighbour = neighboursOf('')) {
  const { height, top, controls, left, right, outer, start, end } = layout;
  const q = Object.fromEntries(NAMES.map(name => [name, points(layout.edges[name], shape[name])]));
  const back = name => curve([...q[name]].reverse());
  const side = (key, x) => curve(points([x, controls, x, height, 1, 0], neighbour('V', key)).reverse());
  const below = height + 6;
  return {
    big: `M${left} ${top}${curve(q.T)}${curve(q.R)}${back('D')}${back('L')}Z`,
    undo: `M${start} ${controls}H${left}${curve(q.A)}${curve(q.V)}V${below}`
      + (outer ? `H${start}V${height}${side('undo', start)}Z` : `H-4V${controls}Z`),
    pause: `M${end} ${controls}H${right}${back('B')}${curve(q.V)}V${below}`
      + (outer ? `H${end}V${height}${side('pause', end)}Z` : `H${end + 4}V${controls}Z`),
    around: surroundings(layout, neighbour),
    sockets: `M${left} ${top}${curve(q.L)}M${left} ${top}${curve(q.T)}${curve(q.R)}`,
  };
}

export function blend(from, to, v) {
  const result = {};
  for (const name of NAMES) {
    result[name] = {};
    for (const key in to[name]) {
      result[name][key] = from[name][key] + (to[name][key] - from[name][key]) * v;
    }
  }
  return result;
}
