import { Board, setText } from '/board.js';
import { Camera } from '/camera.js';
import { duration, pieces, t, translatePage } from '/i18n.js';
import { Invitation, loadInvitation } from '/invitation.js';
import { Outbox } from '/outbox.js';
import * as screens from '/screens.js';
import { play, unlock } from '/sound.js';
import { device, load, newId, save } from '/store.js';
import { Table } from '/table.js';

const $ = id => document.getElementById(id);
const all = selector => document.querySelectorAll(selector);
const SURE_TIME = 4000;
const SETTLING = 400;

translatePage();

// The role belongs to one game: in the next one the device is asked again.
let role = load('role', null); // { game, name, camera }, camera: a display that also takes photos
let starting = false; // this device pressed "Układamy" and becomes a remote
let greeted = false;
let sure = 0; // timer: "Zakończ grę" was pressed once and asks again
let quietUntil = 0;
let code = null; // picture with the QR code for guests
let codeScreen = ''; // the screen for which it was loaded last
let shown = '';
let mode = 'time'; // what the display on a phone shows: 'time', 'stats' or 'code'

const camera = new Camera($('preview'));
const outbox = new Outbox(() => render());
// Every device that is not just a remote also counts pieces, with the space bar.
const table = new Table(() => {
  const roles = { remote: ['remote'], camera: ['remote'], display: ['display', 'remote'] }[role?.name] ?? [];
  return {
    roles: camera.working ? [...roles, 'camera'] : roles,
    // Also just after a reload, before the camera starts.
    camera_failed: (camera.wanted || role?.name === 'camera' || Boolean(role?.camera)) && !camera.working,
  };
});
const board = new Board($('jigsaw'));
const invitation = new Invitation(document.querySelector('[data-invitation]'));
// A laptop or a tablet has room for a display with everything at once.
const roomy = matchMedia('(min-width: 48rem) and (min-height: 36rem)');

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

function setRole(name, more = {}) {
  role = name ? { game: table.view().game, name, ...more } : null;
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

function viewName(view) {
  if (!table.ready) return 'connecting';
  if (!view || view.status === 'finished') return 'start';
  if (role?.game === view.game) return role.name;
  return view.status === 'idle' ? 'start' : 'join';
}

function piecesFor(name, view) {
  const common = {
    view, code, mode, starting, camera, sure: Boolean(sure), connected: table.connected, waiting: outbox.size,
    onPlay: startGame,
    onReturn: () => { act('resume'); choose('remote'); },
    onProbe: () => { location.href = '/probe.html'; },
    onPiece: pressPiece,
    onUndo: () => act('undo'),
    onPause: togglePause,
    onFinish: finish,
    onRetry: () => camera.open(),
    onMode: next => { mode = next; render(); },
  };
  if (name === 'join') return screens.join({ ...common, onRole: choose });
  return screens[name === 'remote' && view.paused ? 'paused' : name]({ ...common, onRole: leaveRole });
}

function render() {
  const view = table.view();
  if (table.ready && !greeted) {
    greeted = true;
    // Someone who opens the app the next day decides whether to go back to that game.
    if (view?.status === 'idle') role = null;
    // After a reload the entry is already in the history.
    if (role && role.game === view?.game && !history.state?.role) history.pushState({ role: role.name }, '');
  }
  if (starting && view?.status === 'open') {
    starting = false;
    choose('remote');
    return;
  }

  const name = viewName(view);
  const page = name === 'display' && roomy.matches;
  const back = !page && Boolean(view?.paused) && ['remote', 'display', 'camera'].includes(name);
  camera.want(name === 'camera' || (name === 'display' && Boolean(role.camera)));
  document.body.dataset.camera = camera.working ? 'live' : '';
  const screen = `${name} ${page} ${back}`;
  if (screen !== shown) {
    shown = screen;
    forgetQuestion();
    if (name !== 'display') mode = 'time';
    document.body.dataset.view = name;
    document.body.dataset.surface = page ? 'page' : back ? 'back' : 'front';
    $('page').hidden = !page;
    $('jigsaw').toggleAttribute('hidden', page);
    // The bar at the top of the phone gets the colour of the screen.
    document.querySelector('meta[name=theme-color]').content = getComputedStyle(document.body).backgroundColor;
  }
  // Loaded in advance, so that it is ready when a pause comes, and again in every pause.
  const wantsCode = !page && ['remote', 'display'].includes(name) ? screen : '';
  if (wantsCode !== codeScreen) {
    codeScreen = wantsCode;
    if (wantsCode) loadInvitation().then(loaded => { code = loaded.code; render(); }, () => { codeScreen = ''; });
  }
  invitation.show(page);
  if (page) showPage(view);
  else board.show({ game: view?.game ?? 'puzlaro', count: view?.count ?? 0, back, pieces: piecesFor(name, view) });
}

/* The display on a big screen. */
function showPage(view) {
  $('display-offline').hidden = table.connected;
  setText($('display-total'), duration(view.total_ms));
  setText($('display-count'), pieces(view.count));
  setText($('display-piece'), duration(view.piece_ms));
  setText($('display-pause'), t(view.paused ? 'remote.resume' : 'remote.pause'));
  $('display-undo').disabled = view.mine === 0;
  const notices = [
    view.paused && 'display.paused',
    !view.paused && view.status === 'idle' && 'display.idle',
    view.camera?.lost && 'camera.lost',
    camera.problem && `camera.${camera.problem}`,
  ].filter(Boolean);
  $('display-notice').hidden = !notices.length;
  setText($('display-notice'), notices.map(key => t(key)).join('. '));
  setText($('display-camera'), t(role.camera ? 'camera.off' : 'camera.on'));
  setText($('display-finish'), t(sure ? 'game.finishSure' : 'game.finish'));
  $('display-finish').classList.toggle('sure', Boolean(sure));
}

$('display-undo').addEventListener('click', () => act('undo'));
$('display-pause').addEventListener('click', togglePause);
$('display-role').addEventListener('click', leaveRole);
$('display-finish').addEventListener('click', finish);
$('display-camera').addEventListener('click', () => setRole('display', { camera: !role.camera }));

camera.addEventListener('change', () => queueMicrotask(() => { render(); table.introduce(); }));
table.addEventListener('photo', async ({ detail: { game, number, reason } }) => {
  const photo = await camera.take(() => table.link.now());
  if (photo) outbox.add({ id: newId(), device, game, number, reason, ...photo });
});

addEventListener('popstate', event => {
  if (table.ready && table.view()) setRole(event.state?.role ?? null);
});

/* The space bar counts wherever the focus is, so a click on "Cofnij" before it does no harm. */
addEventListener('keydown', event => {
  const counts = ['remote', 'display', 'camera'].includes(document.body.dataset.view);
  if (event.key !== ' ' || !counts || event.target.matches?.('input')) return;
  event.preventDefault();
  document.activeElement?.blur();
  if (!event.repeat) pressPiece();
});

table.addEventListener('change', render);
table.addEventListener('confirmed', event => play(table.sound, event.detail));
roomy.addEventListener('change', render);
setInterval(render, 250);
render();

/* The screen stays on during a game. The system releases the lock when the page is hidden. */
let lock = null;
async function stayAwake() {
  const wanted = !document.hidden && ['remote', 'display', 'camera'].includes(document.body.dataset.view);
  if (!wanted || (lock && !lock.released) || !navigator.wakeLock) return;
  try { lock = await navigator.wakeLock.request('screen'); } catch { /* battery saver may refuse */ }
}
document.addEventListener('visibilitychange', stayAwake);
document.addEventListener('click', () => setTimeout(stayAwake, 300));
