import { Board, setText } from '/board.js';
import { duration, pieces, t, translatePage } from '/i18n.js';
import { Invitation, loadInvitation } from '/invitation.js';
import * as screens from '/screens.js';
import { play, unlock } from '/sound.js';
import { load, save } from '/store.js';
import { Table } from '/table.js';

const $ = id => document.getElementById(id);
const all = selector => document.querySelectorAll(selector);
const SURE_TIME = 4000;
const SETTLING = 400;

translatePage();

// The role belongs to one game: in the next one the device is asked again.
let role = load('role', null); // { game, name }
let starting = false; // this device pressed "Układamy" and becomes a remote
let greeted = false;
let sure = 0; // timer: "Zakończ grę" was pressed once and asks again
let quietUntil = 0;
let code = null; // picture with the QR code for guests
let codeScreen = ''; // the screen for which it was loaded last
let shown = '';

// The display also counts pieces, with the space bar.
const rolesNow = () => ({ remote: ['remote'], camera: ['camera'], display: ['display', 'remote'] })[role?.name] ?? [];
const table = new Table(rolesNow);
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

function setRole(name) {
  role = name ? { game: table.view().game, name } : null;
  save('role', role);
  table.link.introduce();
  render();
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
    view, code, sure: Boolean(sure), connected: table.connected, starting,
    onPlay: startGame,
    onReturn: () => { act('resume'); choose('remote'); },
    onProbe: () => { location.href = '/probe.html'; },
    onPiece: pressPiece,
    onUndo: () => act('undo'),
    onPause: togglePause,
    onFinish: finish,
  };
  if (name === 'join') return screens.join({ ...common, onRole: choose });
  const back = view?.paused && ['remote', 'display'].includes(name);
  return screens[back ? 'paused' : name]({ ...common, onRole: leaveRole });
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
  const back = !page && Boolean(view?.paused) && ['remote', 'display'].includes(name);
  const screen = `${name} ${page} ${back}`;
  if (screen !== shown) {
    shown = screen;
    forgetQuestion();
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
  $('offline').hidden = table.connected;
  setText($('display-total'), duration(view.total_ms));
  setText($('display-count'), pieces(view.count));
  setText($('display-piece'), duration(view.piece_ms));
  setText($('display-pause'), t(view.paused ? 'remote.resume' : 'remote.pause'));
  $('display-undo').disabled = view.mine === 0;
  $('display-notice').hidden = !view.paused && view.status !== 'idle';
  setText($('display-notice'), t(view.paused ? 'display.paused' : 'display.idle'));
  setText($('display-finish'), t(sure ? 'game.finishSure' : 'game.finish'));
  $('display-finish').classList.toggle('sure', Boolean(sure));
}

$('display-undo').addEventListener('click', () => act('undo'));
$('display-pause').addEventListener('click', togglePause);
$('display-role').addEventListener('click', leaveRole);
$('display-finish').addEventListener('click', finish);

addEventListener('popstate', event => {
  if (table.ready && table.view()) setRole(event.state?.role ?? null);
});

/* The space bar counts wherever the focus is, so a click on "Cofnij" before it does no harm. */
addEventListener('keydown', event => {
  const counts = ['remote', 'display'].includes(document.body.dataset.view);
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
