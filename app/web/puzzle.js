/* The details of a puzzle, typed on an ordinary form. */
import { cameFromApp } from '/back.js';
import { t, translatePage } from '/i18n.js';
import { boxOf, loadPuzzles, remove, saveBox, saveDetails } from '/shelf.js';
import { screenChanged } from '/taps.js';

const SURE_TIME = 10000; // there is a sentence to read before the second tap
const $ = id => document.getElementById(id);
const id = new URLSearchParams(location.search).get('id');

translatePage();

const say = key => { $('problem').textContent = key ? t(key) : ''; };

/* '1 000' -> 1000, '' -> null. Throws when it is not a number of pieces. */
function number(field, lowest) {
  const text = $(field).value.replace(/\s/g, '');
  if (!text) return null;
  const value = Number(text);
  if (!Number.isInteger(value) || value < lowest || value > 100000) throw new RangeError(field);
  return value;
}

/* The last digit of a barcode is calculated from the others, see app/shelf.py. */
function code() {
  const digits = $('ean').value.replace(/\s/g, '');
  if (!digits) return null;
  const sum = [...digits].reverse().reduce((all, digit, i) => all + Number(digit) * (i % 2 ? 3 : 1), 0);
  if (!/^(\d{8}|\d{12}|\d{13})$/.test(digits) || sum % 10) throw new RangeError('ean');
  return digits;
}

function show(puzzle) {
  for (const field of ['name', 'size', 'missing', 'ean', 'note']) $(field).value = puzzle[field] ?? '';
  $('given').checked = puzzle.given;
  // What the games say cannot be changed here.
  $('solved-row').hidden = puzzle.times > 0 && !puzzle.solved_at;
  $('solved').checked = Boolean(puzzle.solved_at);
  $('picture').hidden = !puzzle.box;
  if (puzzle.box) $('picture').src = boxOf(puzzle);
  for (const part of ['form', 'remove', 'picture-button', 'save']) $(part).hidden = false;
  if (!puzzle.size) $('size').focus();
}

async function save(puzzle) {
  const solved = $('solved').checked;
  const details = {
    name: $('name').value, size: number('size', 1), missing: number('missing', 0), note: $('note').value,
    ean: code(), given: $('given').checked, solved_at: solved ? puzzle.solved_at ?? Date.now() : null,
  };
  await saveDetails(id, details);
  if ($('box').files[0]) await saveBox(id, $('box').files[0]);
}

/* The photo chosen on the form is visible at once. */
$('box').addEventListener('change', () => {
  const [file] = $('box').files;
  if (!file) return;
  $('picture').src = URL.createObjectURL(file);
  $('picture').hidden = false;
});

try {
  const puzzle = (await loadPuzzles()).find(one => one.id === id);
  if (puzzle) {
    $('back').href = `/?puzzle=${id}`;
    show(puzzle);
    $('form').addEventListener('submit', async event => {
      event.preventDefault();
      $('save').disabled = true;
      say(null);
      try {
        await save(puzzle);
        // One screen up, where the new details are read again.
        if (cameFromApp()) history.back();
        else location.replace(`/?puzzle=${id}`);
      } catch (error) {
        say(!(error instanceof RangeError) ? 'form.failed' : error.message === 'ean' ? 'form.wrongCode' : 'form.wrong');
        $('save').disabled = false;
      }
    });
  } else $('gone').hidden = false;
} catch { say('form.failed'); $('form').hidden = false; }

/* As "Zakończ grę": the piece turns red and asks once more. */
let sure = 0;
function ask(asking) {
  screenChanged();
  $('remove').textContent = t(asking ? 'game.finishSure' : 'form.remove');
  $('remove').dataset.tone = asking ? 'red' : 'back';
  $('keeps').hidden = !asking;
}
$('remove').addEventListener('click', async () => {
  if (!sure) {
    ask(true);
    sure = setTimeout(() => { sure = 0; ask(false); }, SURE_TIME);
    return;
  }
  clearTimeout(sure);
  try { await remove(id); location.replace('/?shelf'); } catch { sure = 0; ask(false); say('form.failed'); }
});
