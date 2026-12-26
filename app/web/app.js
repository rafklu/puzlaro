import { Board, setText } from '/board.js';
import { Camera } from '/camera.js';
import { pieces, t, translatePage } from '/i18n.js';
import { loadInvitation } from '/invitation.js';
import { Outbox } from '/outbox.js';
import * as screens from '/screens.js';
import { play, unlock } from '/sound.js';
import { device, load, newId, save } from '/store.js';
import { Table } from '/table.js';

const $ = id => document.getElementById(id);
const SURE_TIME = 4000;
const SETTLING = 400;
const ROLE_LASTS = 6 * 3600 * 1000;

translatePage();

// { game, name, counts, at }, counts: a camera that also counts pieces. The role is chosen before
// the game: `game` is null until it starts, and again after it ends.
let role = load('role', null);
let starting = false; // this device pressed "Układamy"
let greeted = false;
let sure = 0; // timer: "Zakończ grę" was pressed once and asks again
let quietUntil = 0;
let invitation = {}; // address for guests and its QR code
let codeScreen = ''; // the screen for which it was loaded last
let shown = '';
let mode = 'time'; // what the display on a phone shows: 'time', 'stats' or 'code'

const camera = new Camera($('preview'));
const outbox = new Outbox(() => render());
// A camera also counts pieces, with the space bar, so that a laptop alone is enough to play.
const table = new Table(() => {
  const roles = { remote: ['remote'], camera: ['remote'], display: ['display'] }[role?.name] ?? [];
  return {
    roles: camera.working ? [...roles, 'camera'] : roles,
    // Also just after a reload, before the camera starts.
    camera_failed: (camera.wanted || role?.name === 'camera') && !camera.working,
  };
});
const board = new Board($('jigsaw'));
const computer = matchMedia('(hover: hover) and (pointer: fine)');

function act(type) {
  unlock();
  table.act(type);
  const view = table.view();
  if (!view) return;
  const said = {
    click: pieces(view.count),
    undo: t('say.undone', { count: pieces(view.count) }),
    pause: t('say.paused'),
    resume: t('say.resumed'),
  }[type];
  if (said) setText($('say'), said);
}

/* The big piece and the space bar. In a pause they only resume the game. */
function pressPiece() {
  // The second tap of a double tap on "Układamy" or "Klikam" is not a placed piece.
  if (performance.now() < quietUntil) return;
  act(table.view()?.paused ? 'resume' : 'click');
}

function togglePause() { act(table.view()?.paused ? 'resume' : 'pause'); }

/* Ending cannot be undone, so the button turns red and asks once more. */
function finish() {
  if (sure) { forgetQuestion(); act('finish'); return; }
  sure = setTimeout(() => { forgetQuestion(); render(); }, SURE_TIME);
  render();
}

function forgetQuestion() { clearTimeout(sure); sure = 0; }

function setRole(name) {
  const view = table.view();
  role = name ? { game: view?.status === 'open' ? view.game : null, name, at: Date.now() } : null;
  save('role', role);
  render();
  table.introduce();
}

function choose(name) {
  unlock();
  quietUntil = performance.now() + SETTLING;
  setRole(name);
  // The system "back" gesture leads from a role to the choice of roles.
  history.pushState({ role: name }, '');
}

/* An app opened from the home screen icon has no "back", so every role has a button for this. */
function leaveRole() {
  history.replaceState(null, '');
  setRole(null);
}

function startGame() {
  unlock();
  starting = true;
  table.start();
  render();
  setTimeout(() => { starting = false; render(); }, 5000);
}

/* `ready` is a device with a role that waits for the start. */
function viewName(view) {
  if (!table.ready) return 'connecting';
  if (!role) return 'join';
  if (role.game && role.game === view?.game) return role.name;
  return view?.status === 'open' ? 'join' : 'ready';
}

/* Someone who opens the app the next day chooses again, and decides whether to go back to a game
   that waits. */
function isOld(view) {
  if (role.game) return role.game !== view?.game || view.status !== 'open';
  return !(Date.now() - role.at < ROLE_LASTS);
}

/* The role goes with the game: devices that wait enter it together when somebody starts it, and
   after the end they wait for the next one in the same roles. */
function followGame(view) {
  const open = view?.status === 'open';
  if (open) starting = false;
  if (!role) return;
  if (open && !role.game) {
    role.game = view.game;
    quietUntil = performance.now() + SETTLING;
  } else if (role.game === view?.game && view.status === 'finished') {
    Object.assign(role, { game: null, at: Date.now() });
  } else return;
  save('role', role);
}

function piecesFor(name, view) {
  const common = {
    view, invitation, mode, starting, cameras: table.cameras, before: name === 'ready', camera, keys: computer.matches && !load('space', false),
    counts: Boolean(role?.counts), sure: Boolean(sure), connected: table.connected, waiting: outbox.size,
    onPlay: startGame,
    onReturn: () => act('resume'),
    onProbe: () => { location.href = '/probe.html'; },
    onPiece: pressPiece,
    onUndo: () => act('undo'),
    onPause: togglePause,
    onFinish: finish,
    onRetry: () => camera.open(),
    onAddress: () => { location.href = '/address.html'; },
    onMode: next => { mode = next; render(); },
  };
  if (name === 'connecting') return screens.connecting();
  if (name === 'join') return screens.choice({ ...common, onRole: choose });
  return screens[role.name]({ ...common, onRole: leaveRole });
}

function render() {
  const view = table.view();
  if (table.ready && !greeted) {
    greeted = true;
    if (role && isOld(view)) role = null;
    // After a reload the entry is already in the history.
    if (role && !history.state?.role) history.pushState({ role: role.name }, '');
  }
  if (table.ready) followGame(view);

  const name = viewName(view);
  const back = Boolean(view?.paused) && ['remote', 'display', 'camera'].includes(name);
  camera.want(role?.name === 'camera' && ['ready', 'camera'].includes(name));
  document.body.dataset.camera = camera.working ? 'live' : '';
  const screen = `${name} ${role?.name} ${back}`;
  if (screen !== shown) {
    shown = screen;
    forgetQuestion();
    if (name !== 'display' || back) mode = 'time';
    document.body.dataset.view = name;
    document.body.dataset.surface = back ? 'back' : 'front';
    // The bar at the top of the phone gets the colour of the screen.
    document.querySelector('meta[name=theme-color]').content = getComputedStyle(document.body).backgroundColor;
  }
  // Loaded in advance, so that it is ready when a pause comes, and again in every pause.
  const wantsCode = ['remote', 'display', 'camera'].includes(name) ? screen : '';
  if (wantsCode !== codeScreen) {
    codeScreen = wantsCode;
    if (wantsCode) loadInvitation().then(loaded => { invitation = loaded; render(); }, () => { codeScreen = ''; });
  }
  board.show({ game: view?.game ?? 'puzlaro', count: view?.count ?? 0, back, pieces: piecesFor(name, view) });
}

camera.addEventListener('change', () => queueMicrotask(() => { render(); table.introduce(); }));
table.addEventListener('photo', async ({ detail: { game, number, reason } }) => {
  const photo = await camera.take(() => table.link.now());
  if (photo) outbox.add({ id: newId(), device, game, number, reason, ...photo });
});

addEventListener('popstate', event => {
  if (table.ready) setRole(event.state?.role ?? null);
});

/* On a computer the space bar counts a piece and Backspace undoes it, wherever the focus is. */
addEventListener('keydown', event => {
  if (![' ', 'Backspace'].includes(event.key) || !['remote', 'camera'].includes(document.body.dataset.view)) return;
  event.preventDefault();
  document.activeElement?.blur();
  if (event.repeat) return;
  if (event.key === ' ') {
    save('space', true);
    if (role.name === 'camera' && !role.counts) { role.counts = true; save('role', role); }
    pressPiece();
  } else if (!table.view()?.paused) act('undo');
});

table.addEventListener('change', render);
table.addEventListener('confirmed', event => play(table.sound, event.detail));
setInterval(render, 250);
render();

/* The screen stays on during a game. The system releases the lock when the page is hidden. */
let lock = null;
async function stayAwake() {
  const wanted = !document.hidden && ['ready', 'remote', 'display', 'camera'].includes(document.body.dataset.view);
  if (!wanted || (lock && !lock.released) || !navigator.wakeLock) return;
  try { lock = await navigator.wakeLock.request('screen'); } catch { /* battery saver may refuse */ }
}
document.addEventListener('visibilitychange', stayAwake);
document.addEventListener('click', () => setTimeout(stayAwake, 300));
