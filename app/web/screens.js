/* What lies on the pieces of the jigsaw on each screen. The same things are always in the
   same places: the main thing in the middle, "Zmień rolę" at the top left, warnings and
   "Zakończ grę" at the top right and the way into the game at the bottom right. Only a device
   that counts pieces can pause or end the game. Blue is the main action,
   yellow are the other buttons. */
import { duration, pace, photos, pieces, t } from '/i18n.js';

/* Two short lines instead of one long, because tabs of the neighbours may take up the sides. */
function halves(text) {
  const spaces = [...text.matchAll(/ /g)].map(match => match.index);
  if (!spaces.length) return [text];
  const cut = spaces.reduce((best, i) =>
    (Math.abs(i - text.length / 2) <= Math.abs(best - text.length / 2) ? i : best));
  return [text.slice(0, cut), text.slice(cut + 1)];
}

function corner(id, place, text, press, more = {}) {
  const parts = halves(text);
  const longest = Math.max(...parts.map(part => part.length));
  const size = longest > 9 ? 18 : longest > 8 ? 20 : 22;
  const lines = parts.map((part, i) => ({
    text: part, size, dy: parts.length === 1 ? 8 : i * 27 - 5,
  }));
  return { id, place, tone: 'yellow', lines, label: text, press, ...more };
}

const heading = (text, dy = -56) => ({ text, size: 22, dy });

const pauseButton = (paused, press) =>
  corner('pause', 'bottomRight', t(paused ? 'remote.resume' : 'remote.pause'), press);

const finishButton = (sure, press, tone = 'yellow') =>
  corner('finish', 'topRight', t(sure ? 'game.finishSure' : 'game.finish'), press, { tone: sure ? 'red' : tone });

/* A piece is missing from the jigsaw: something the game needs is gone. */
const missing = (id, place, text) => corner(id, place, text, undefined, { tone: 'hole' });

/* One warning at a time. Without a connection nothing is known about the camera. */
function warnings({ view, connected }) {
  if (!connected) return [missing('offline', 'topRight', t('app.noConnection'))];
  return view?.camera?.lost ? [missing('no-camera', 'topRight', t('camera.lost'))] : [];
}

/* A number with a word below it, not a button. */
function counter(id, place, text, note) {
  const [number, word] = text.split(' ');
  const lines = [{ id: `${id}-count`, text: number, size: 40, dy: 8 }, { id: `${id}-word`, text: word, size: 18, dy: 32 }];
  if (note) lines.push({ id: `${id}-note`, text: note, size: 16, dy: 52 });
  return { id, place, tone: 'none', lines };
}

export function connecting() {
  return [{
    id: 'connecting', place: 'big', tone: 'blue',
    lines: [{ text: t('app.title'), size: 58, dy: 12 }, { text: t('app.connecting'), size: 20, dy: 52 }],
  }];
}

/* `view` is the last game or null. A game that waits can be continued. */
export function start({ view, connected, starting, onPlay, onReturn, onProbe }) {
  const disabled = !connected || starting;
  const lines = [
    heading(t('app.title')),
    { text: t('start.play'), size: 48, dy: 12 },
  ];
  if (view) {
    lines.push(
      { text: t('start.last'), size: 18, dy: 56 },
      { id: 'last', text: t('start.result', { count: pieces(view.count), time: duration(view.total_ms) }), size: 18, dy: 80 },
    );
  }
  const screen = [
    { id: 'play', place: 'big', tone: 'blue', lines, label: t('start.play'), press: onPlay, disabled },
    corner('probe', 'bottomLeft', t('app.probe'), onProbe),
    ...warnings({ connected }),
  ];
  if (view?.status === 'idle') {
    screen.push(corner('return', 'bottomRight', t('start.return'), onReturn, { disabled }));
  }
  return screen;
}

export function join({ view, connected, onRole }) {
  return [
    {
      id: 'join-remote', place: 'big', tone: 'blue', label: t('join.remote'), press: () => onRole('remote'),
      lines: [
        heading(t('join.title')),
        { text: t('join.remote'), size: 64, dy: 18 },
        { text: pieces(view.count), size: 20, dy: 58 },
      ],
    },
    corner('join-camera', 'bottomLeft', t('join.camera'), () => onRole('camera')),
    corner('join-display', 'bottomRight', t('join.display'), () => onRole('display')),
    ...warnings({ view, connected }),
  ];
}

/* `keys`: tell about the space bar, on a computer where nobody has used it yet. */
export function remote({ view, connected, keys, onPiece, onUndo, onPause }) {
  const time = duration(view.piece_ms);
  return [
    {
      id: 'big', place: 'big', tone: 'blue', label: t('remote.piece'), press: onPiece,
      lines: [
        { id: 'timer', text: time, size: { 4: 100, 5: 88 }[time.length] ?? 62, dy: 22 },
        { id: 'count', text: pieces(view.count), size: 20, dy: 58 },
        ...(keys ? [{ id: 'keys', text: t('remote.space'), size: 17, dy: 84 }] : []),
      ],
    },
    corner('undo', 'topLeft', t('remote.undo'), onUndo),
    pauseButton(false, onPause),
    ...warnings({ view, connected }),
  ];
}

/* Only the computer with the container may not know its address. Without it there is no QR code. */
function askForAddress(onAddress) {
  const text = t('guest.missing');
  return { label: text, press: onAddress, lines: halves(text).map((part, i) => ({ text: part, size: 26, dy: i * 34 - 8 })) };
}

/* The back of the board. `code` is the picture with the QR code for guests. They cannot join
   while the brain is out of reach, so without a connection there is only a hint. */
export function paused({ view, connected, invitation: { code, editable }, sure, onRole, onFinish, onPause, onAddress }) {
  const hint = t('remote.tapToResume');
  const needsAddress = connected && editable && !code;
  const middle = needsAddress ? askForAddress(onAddress) : connected && code
    ? {
      label: t('guest.qr'),
      image: { id: 'code', href: code, size: 204, dy: -118 },
      lines: [{ id: 'scan', text: t('remote.scan'), size: 19, dy: 112 }],
    }
    : {
      label: hint,
      press: onPause,
      lines: [
        { id: 'count', text: hint, size: 20, dy: connected ? 7 : -8 },
        ...(connected ? [] : [{ text: t('app.noConnection'), size: 20, dy: 22 }]),
      ],
    };
  return [
    { id: 'big', place: 'big', tone: 'back', ...middle },
    corner('role', 'topLeft', t('role.change'), onRole, { tone: 'back' }),
    counter('status', 'bottomLeft', pieces(view.count)),
    finishButton(sure, onFinish, 'back'),
    pauseButton(true, onPause),
  ];
}

/* Four numbers about the whole team, one on each of the four joined pieces. */
function statistics(stats) {
  if (!stats) return halves(t('stats.soon')).map((text, i) => ({ text, size: 20, dy: i * 28 - 6 }));
  const places = [[-68, -84], [68, -84], [-68, 62], [68, 62]];
  const values = [
    ['average', pace(stats.average_ms)], ['fastest', pace(stats.fastest_ms)],
    ['longest', pace(stats.longest_ms)], ['recent', stats.recent],
  ];
  return values.flatMap(([name, value], i) => {
    const [dx, dy] = places[i];
    return [
      { id: `stats-${name}`, text: String(value), size: 34, dx, dy },
      ...halves(t(`stats.${name}`)).map((text, line) => ({ text, size: 16, dx, dy: dy + 24 + line * 19 })),
    ];
  });
}

/* Only for watching: nothing here changes the game. `mode` is 'time', 'stats' or 'code'. */
export function display({ view, connected, invitation: { url, code, editable }, mode, onRole, onMode, onAddress }) {
  const tone = view.paused ? 'back' : 'yellow';
  const middle = { id: 'watch', place: 'big', tone: view.paused ? 'back' : 'blue' };
  if (mode === 'code' && code && connected) {
    middle.label = t('guest.qr');
    middle.image = { id: 'watch-code', href: code, size: 204, dy: -118 };
    middle.lines = [{ text: editable ? new URL(url).host : t('remote.scan'), size: 19, dy: 112 }];
    if (editable) Object.assign(middle, { label: t('guest.change'), press: onAddress });
  } else if (mode === 'code' && connected && editable) {
    Object.assign(middle, askForAddress(onAddress));
  } else if (mode === 'code') {
    middle.lines = [{ text: t('app.noConnection'), size: 26, dy: 9 }];
  } else if (mode === 'stats') {
    middle.lines = statistics(view.stats);
  } else if (view.paused) {
    middle.lines = [
      { text: t('display.paused'), size: 64, dy: 14 },
      { id: 'count', text: pieces(view.count), size: 20, dy: 54 },
    ];
  } else {
    const total = duration(view.total_ms);
    middle.lines = [
      heading(t(view.status === 'idle' ? 'display.waiting' : 'display.total'), -66),
      { id: 'total', text: total, size: { 4: 88, 5: 84 }[total.length] ?? 66, dy: 18 },
      { id: 'count', text: pieces(view.count), size: 20, dy: 56 },
    ];
    if (view.count) middle.lines.push({ text: t('display.since', { time: duration(view.piece_ms) }), size: 17, dy: 82 });
  }
  const toggle = (id, place, name, shown, hidden) =>
    corner(id, place, t(mode === name ? shown : hidden), () => onMode(mode === name ? 'time' : name), { tone });
  return [
    middle,
    corner('role', 'topLeft', t('role.change'), onRole, { tone }),
    toggle('show-stats', 'bottomLeft', 'stats', 'display.hideStats', 'display.showStats'),
    toggle('show-code', 'bottomRight', 'code', 'display.hideCode', 'display.showCode'),
    ...warnings({ view, connected }),
  ];
}

/* `camera` is { working, problem }, `waiting` is the number of photos not sent yet.
   `counts`: this camera also counts pieces. Now it is the space bar of a laptop, later the voice
   commands. Such a device can also pause and end the game, any other camera only takes photos. */
export function camera({ view, connected, sure, keys, counts, camera: { working, problem }, waiting, onRole, onFinish, onPause, onRetry }) {
  const tone = view.paused ? 'back' : 'yellow';
  const middle = {
    id: 'camera', place: 'big', tone: 'window', label: t('camera.live'),
    lines: [{ id: 'count', text: pieces(view.count), size: 22, dy: keys ? 84 : 110, over: true }],
  };
  if (keys) middle.lines.push({ id: 'keys', text: t('remote.space'), size: 18, dy: 110, over: true });
  if (!working) {
    Object.assign(middle, {
      tone: 'blue', label: undefined, press: problem ? onRetry : undefined,
      lines: [
        { text: t('camera.title'), size: 54, dy: -4 },
        { id: 'camera-problem', text: t(problem ? `camera.${problem}` : 'camera.opening'), size: 20, dy: 34 },
        ...(problem ? [{ text: t('camera.retry'), size: 18, dy: 62 }] : []),
      ],
    });
  }
  const screen = [
    middle,
    corner('role', 'topLeft', t('role.change'), onRole, { tone }),
    counter('photos', 'bottomLeft', photos(view.photos), waiting > 1 ? t('camera.queue', { n: waiting }) : ''),
  ];
  const warning = warnings({ connected }); // its own missing camera shows in the middle
  if (warning.length) screen.push(...warning);
  else if (counts) screen.push(finishButton(sure, onFinish, tone));
  if (counts) screen.push(pauseButton(view.paused, onPause));
  else if (view.paused) {
    screen.push({ id: 'camera-pause', place: 'bottomRight', tone: 'none', lines: [{ text: t('display.paused'), size: 24, dy: 8 }] });
  }
  return screen;
}
