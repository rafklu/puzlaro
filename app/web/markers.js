/* The four markers in the corners of the mat. With them the analysis turns every photo into a view
   from above, so a camera that does not see them is worth noticing before the game. */
import { detectorOf } from '/reader.js';

const NUMBERS = ['73501', '73502', '73503', '73504']; // clockwise from the top left, see docs/markers.py
// Two sizes, because a small picture hides blur and a big one shows markers that are far away.
const SIDES = [2560, 1280];

export const ALL = NUMBERS.length;

/* `source` is a photo or the live picture. Returns [{ corner: 1 to 4, points }], the corners of each
   marker in the pixels of `width` x `height`, or null when this browser cannot look for them. */
export async function findMarkers(source, width, height) {
  try {
    const detector = await detectorOf(['micro_qr_code']);
    const canvas = document.createElement('canvas');
    const found = new Map();
    for (const side of SIDES) {
      const scale = Math.min(1, side / Math.max(width, height));
      Object.assign(canvas, { width: Math.round(width * scale), height: Math.round(height * scale) });
      canvas.getContext('2d', { willReadFrequently: true }).drawImage(source, 0, 0, canvas.width, canvas.height);
      for (const { rawValue, cornerPoints } of await detector.detect(canvas)) {
        const corner = NUMBERS.indexOf(rawValue) + 1;
        if (!corner || found.has(corner)) continue;
        found.set(corner, cornerPoints.map(({ x, y }) => [Math.round(x / scale), Math.round(y / scale)]));
      }
      if (found.size === ALL) break;
    }
    return [...found].map(([corner, points]) => ({ corner, points })).sort((a, b) => a.corner - b.corner);
  } catch { return null; }
}

/* The same for a photo that is already a file. */
export async function markersOn(blob) {
  try {
    const picture = await createImageBitmap(blob);
    const found = await findMarkers(picture, picture.width, picture.height);
    picture.close();
    return found;
  } catch { return null; }
}

/* 1,10,20,30,20,30,40,10,40;2,... : the corner and the four points. */
export const written = markers => markers.map(({ corner, points }) => [corner, ...points.flat()].join()).join(';');
