/* What a public database says about the barcode of a box. Shops fill it in, so the name of a puzzle
   comes with the maker, the number of pieces and advertising, in a different order every time. */
const TIMEOUT = 15000;
const PICTURE_TIMEOUT = 6000;
const MOST_PICTURES = 4;
const BIG_ENOUGH = 400; // the longer side of a picture that does not look blurred on a phone
const LONGEST_NAME = 60; // as in app/shelf.py

// No look behind: older iPhones do not know it.
const COUNT = String.raw`(?:^|[^\d.,])(\d{1,2}[ .,]\d{3}|\d{2,5})[\s-]*(?:pieces?|pcs?|pi[eè]ces?|piezas?|teile?|tlg|element[óo]w|elementy|el|pezzi|pz|stukjes|d[ií]lk[ůu]|szt)(?![\p{L}])\.?`;

/* The number of pieces in the first text that has one, or null. */
export function piecesIn(...texts) {
  for (const text of texts) {
    for (const [, digits] of (text ?? '').matchAll(new RegExp(COUNT, 'giu'))) {
      const number = Number(digits.replace(/\D/g, ''));
      if (number >= 20 && number <= 60000) return number;
    }
  }
  return null;
}

const escaped = text => text.replace(/[.*+?^${}()|[\]\\]/g, String.raw`\$&`);

/* 'Trefl Puzzle 1000 Elementów - Psy W Ogrodzie' -> 'Psy W Ogrodzie'. What is not a name becomes a
   border, and the name is the first thing between the borders. */
export function nameIn(title, brand) {
  const maker = brand ? [new RegExp(String.raw`(?:\bby)?(?:^|[^\p{L}])${escaped(brand)}(?!\p{L})`, 'giu')] : [];
  const borders = [
    /\bfor (?:adults|kids|children|ages?)\b.*$/i, /\bages? \d.*$/i, ...maker, new RegExp(COUNT, 'giu'),
    /\b(?:jigsaw|puzz[el]{2}s?|układank[ai]|spiele|set|\d{4,})\b/gi, /[()[\]|"„”]/g, /\s[-–]\s/g,
  ];
  const parts = borders.reduce((text, border) => text.replace(border, '|'), title).split('|')
    .map(part => part.replace(/(\S)\s+by\s.*$/i, '$1').replace(/^[\s,.:;–-]+|[\s,.:;–-]+$/g, '').replace(/,\s*an?$/i, '').replace(/\s+/g, ' '))
    .filter(part => (part.match(/\p{L}/gu)?.length ?? 0) >= 3);
  let name = parts[0] ?? '';
  if (name === name.toUpperCase()) name = name.toLowerCase().replace(/(^|[^\p{L}'’])(\p{L})/gu, (_, before, letter) => before + letter.toUpperCase());
  name = name.charAt(0).toUpperCase() + name.slice(1);
  return name.length > LONGEST_NAME ? name.slice(0, LONGEST_NAME).replace(/\s+\S*$/, '') : name;
}

/* The category alone is not enough: some puzzles are in "Games", some have none. */
const isPuzzle = ({ title, category }) => /puzz|układank/i.test(`${title} ${category}`);

/* { name, size, pictures }, or null when the database does not know such a puzzle. */
export function puzzleIn(answer) {
  const item = answer.items?.find(isPuzzle);
  if (!item) return null;
  const offers = (item.offers ?? []).map(offer => offer.title);
  return {
    name: nameIn(item.title ?? '', item.brand),
    size: piecesIn(item.title, item.size, ...offers, item.description),
    pictures: (item.images ?? []).map(address => address.replace(/^http:/, 'https:')),
  };
}

/* Throws when nobody can say now: no connection, no internet or too many questions today. */
export async function lookUp(code) {
  const response = await fetch(`/barcodes/${code}`, { signal: AbortSignal.timeout(TIMEOUT) });
  if (!response.ok) throw new Error(response.status);
  return puzzleIn(await response.json());
}

/* The addresses come from shops and some do not work any more. The first big one is the best. */
export async function pictureFrom(addresses) {
  const download = async address => {
    try {
      const response = await fetch(address, {
        signal: AbortSignal.timeout(PICTURE_TIMEOUT), credentials: 'omit', referrerPolicy: 'no-referrer',
      });
      if (!response.ok) return null;
      const blob = await response.blob();
      const picture = await createImageBitmap(blob);
      const side = Math.max(picture.width, picture.height);
      picture.close();
      return { blob, side };
    } catch { return null; }
  };
  const found = (await Promise.all(addresses.slice(0, MOST_PICTURES).map(download))).filter(Boolean);
  const best = found.find(({ side }) => side >= BIG_ENOUGH) ?? found.sort((a, b) => b.side - a.side)[0];
  return best?.blob ?? null;
}
