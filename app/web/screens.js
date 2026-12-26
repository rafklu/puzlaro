/* What lies on the pieces of the jigsaw on each screen. The same things are always in the
   same places: the main thing in the middle, "Zakończ grę" at the top left, "Zmień rolę" at
   the top right and the way into the game at the bottom right. Blue is the main action,
   yellow are the other buttons. */
import { duration, pieces, t } from '/i18n.js';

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
  const size = Math.max(...parts.map(part => part.length)) > 8 ? 20 : 22;
  const lines = parts.map((part, i) => ({
    text: part, size, dy: parts.length === 1 ? 8 : i * 27 - 5,
  }));
  return { id, place, tone: 'yellow', lines, label: text, press, ...more };
}

const heading = (text, connected, dy = -56) =>
  ({ text: connected ? text : t('app.noConnection'), size: 22, dy });

const pauseButton = (paused, press) =>
  corner('pause', 'bottomRight', t(paused ? 'remote.resume' : 'remote.pause'), press);

const finishButton = (sure, press, tone = 'yellow') =>
  corner('finish', 'topLeft', t(sure ? 'game.finishSure' : 'game.finish'), press, { tone: sure ? 'red' : tone });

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
    heading(t('app.title'), connected),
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
        heading(t('join.title'), connected),
        { text: t('join.remote'), size: 64, dy: 18 },
        { text: pieces(view.count), size: 20, dy: 58 },
      ],
    },
    corner('join-camera', 'bottomLeft', t('join.camera'), () => onRole('camera')),
    corner('join-display', 'bottomRight', t('join.display'), () => onRole('display')),
  ];
}

export function remote({ view, connected, onPiece, onUndo, onPause }) {
  const time = duration(view.piece_ms);
  const count = pieces(view.count);
  return [
    {
      id: 'big', place: 'big', tone: 'blue', label: t('remote.piece'), press: onPiece,
      lines: [
        { id: 'timer', text: time, size: { 4: 100, 5: 88 }[time.length] ?? 62, dy: 22 },
        { id: 'count', text: connected ? count : `${count}, ${t('remote.offline')}`, size: 20, dy: 58 },
      ],
    },
    corner('undo', 'topLeft', t('remote.undo'), onUndo),
    pauseButton(false, onPause),
  ];
}

/* The back of the board. `code` is the picture with the QR code for guests. They cannot join
   while the brain is out of reach, so without a connection there is only a hint. */
export function paused({ view, connected, code, sure, onRole, onFinish, onPause }) {
  const [number, word] = pieces(view.count).split(' ');
  const hint = t('remote.tapToResume');
  const middle = connected && code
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
    corner('role', 'topRight', t('role.change'), onRole, { tone: 'back' }),
    {
      id: 'status', place: 'bottomLeft', tone: 'none',
      lines: [{ id: 'status-count', text: number, size: 40, dy: 8 }, { id: 'status-word', text: word, size: 18, dy: 32 }],
    },
    finishButton(sure, onFinish, 'back'),
    pauseButton(true, onPause),
  ];
}

export function display({ view, connected, code, sure, onRole, onFinish, onPause }) {
  const total = duration(view.total_ms);
  const lines = [
    heading(t(view.status === 'idle' ? 'display.waiting' : 'display.total'), connected, -66),
    { id: 'total', text: total, size: { 4: 88, 5: 84 }[total.length] ?? 66, dy: 18 },
    { id: 'count', text: pieces(view.count), size: 20, dy: 56 },
  ];
  if (view.count) lines.push({ text: t('display.since', { time: duration(view.piece_ms) }), size: 17, dy: 82 });
  const screen = [
    { id: 'watch', place: 'big', tone: 'blue', lines },
    corner('role', 'topRight', t('role.change'), onRole),
    finishButton(sure, onFinish),
    pauseButton(false, onPause),
  ];
  if (connected && code) {
    screen.push({
      id: 'guests', place: 'bottomLeft', tone: 'none', label: t('guest.qr'),
      image: { id: 'guests-code', href: code, size: 90, dy: -45 },
    });
  }
  return screen;
}

export function camera({ view, connected, sure, onRole, onFinish }) {
  const soon = halves(t('camera.soon'));
  return [
    {
      id: 'camera', place: 'big', tone: 'blue',
      lines: [
        heading(pieces(view.count), connected),
        { text: t('camera.title'), size: 54, dy: 14 },
        ...soon.map((text, i) => ({ text, size: 18, dy: 54 + i * 24 })),
      ],
    },
    corner('role', 'topRight', t('role.change'), onRole),
    finishButton(sure, onFinish),
  ];
}
