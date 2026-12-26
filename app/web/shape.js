/* Shapes of the jigsaw edges, as in docs/remote-model.html. A shape depends only on
   the game and the piece number, so it is the same on every remote. */

// Edge: x1, y1, x2, y2, normal x, normal y, smallest and largest tab.
const EDGES = {
  T: [54, 54, 306, 54, 0, -1, 34, 41],
  R: [306, 54, 306, 384, 1, 0, 34, 41],
  L: [54, 54, 54, 384, -1, 0, 34, 41],
  A: [54, 384, 180, 384, 0, 1, 21, 26],
  B: [180, 384, 306, 384, 0, 1, 21, 26],
  V: [180, 384, 180, 520, 1, 0, 17, 22],
};
const NAMES = Object.keys(EDGES);

export function shapesOf(game) {
  let seed = [...game].reduce((hash, c) => Math.imul(hash ^ c.charCodeAt(0), 16777619), 2166136261);
  const random = () => {
    seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
  const between = (a, b) => a + random() * (b - a);
  // The order of random draws is part of the shape: do not rearrange.
  const fresh = (name, side) => ({
    s: side,
    o: name === 'R' || name === 'L'
      ? (random() < .5 ? between(-.29, -.23) : between(.22, .27))
      : between(-.12, .12),
    k: between(EDGES[name][6], EDGES[name][7]),
    b: between(-7, 7),
    c: between(-7, 7),
    l: between(-.3, .3),
  });
  const shapes = [];
  return n => {
    while (shapes.length <= n) {
      const last = shapes.at(-1);
      const next = {};
      for (const name of NAMES) {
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
      shapes.push(next);
    }
    return shapes[n];
  };
}

function points(name, p) {
  const [x1, y1, x2, y2, nx, ny] = EDGES[name];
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

export function outlines(shape) {
  const q = Object.fromEntries(NAMES.map(name => [name, points(name, shape[name])]));
  const back = name => curve([...q[name]].reverse());
  return {
    big: `M54 54${curve(q.T)}${curve(q.R)}${back('B')}${back('A')}${back('L')}Z`,
    undo: `M-4 384H54${curve(q.A)}${curve(q.V)}V526H-4Z`,
    pause: `M364 384H306${back('B')}${curve(q.V)}V526H364Z`,
    cut: `M0 54H54M306 54H360M54 0V54M306 0V54M54 54${curve(q.L)}M54 54${curve(q.T)}${curve(q.R)}`,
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
