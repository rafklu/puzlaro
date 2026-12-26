/* Reads barcodes from the live picture, only from the part that is on the screen. */
const PAUSE = 120; // between two looks, so that the phone stays cool
const WIDTH = 1280; // enough for a code that takes a quarter of the picture
const SHAPE = 234 / 360; // height to width of the picture above the bar, as in app.css
const FOLDER = '/barcode-detector/';

let library = null;

async function openLibrary() {
  const { BarcodeDetector, prepareZXingModule } = await import(`${FOLDER}ponyfill.js`);
  await prepareZXingModule({ overrides: { locateFile: file => FOLDER + file }, fireImmediately: true });
  return BarcodeDetector;
}

/* Loaded only when needed, because it is as big as the rest of the app. After a failure the next
   call tries again. */
export async function detectorOf(formats) {
  library ??= openLibrary();
  try {
    return new (await library)({ formats });
  } catch (error) {
    library = null;
    throw error;
  }
}

export class Reader {
  #video;
  #found;
  #wanted = false;
  #working = false;
  #canvas = document.createElement('canvas');
  #last = null;

  /* `found(code)` is called with 13 digits, again and again while the code is visible. */
  constructor(video, found) {
    this.#video = video;
    this.#found = found;
  }

  want(wanted) {
    this.#wanted = wanted;
    if (wanted && !this.#working) this.#work();
  }

  async #work() {
    this.#working = true;
    this.#last = null;
    try {
      const detector = await detectorOf(['ean_13', 'upc_a']);
      for (let turn = 0; this.#wanted; turn += 1) {
        if (!document.hidden) this.#consider(await this.#look(detector, turn % 2 ? 2 : 1));
        await new Promise(resolve => setTimeout(resolve, PAUSE));
      }
    } catch { /* without it a photo still works, and the next visit tries again */ }
    this.#working = false;
  }

  /* Every second look is closer, for a small code or one that is far away. */
  async #look(detector, zoom) {
    const { videoWidth, videoHeight } = this.#video;
    if (!videoWidth) return null;
    const width = Math.min(videoWidth, videoHeight / SHAPE) / zoom;
    const height = width * SHAPE;
    const scale = Math.min(1, WIDTH / width);
    Object.assign(this.#canvas, { width: Math.round(width * scale), height: Math.round(height * scale) });
    this.#canvas.getContext('2d', { willReadFrequently: true }).drawImage(
      this.#video, (videoWidth - width) / 2, (videoHeight - height) / 2, width, height, 0, 0, this.#canvas.width, this.#canvas.height,
    );
    const codes = await detector.detect(this.#canvas);
    // Two boxes at once would be a guess.
    return codes.length === 1 ? codes[0].rawValue.padStart(13, '0') : null;
  }

  /* One wrong look must not find a wrong puzzle, so the same code has to be read twice. */
  #consider(code) {
    if (!code) return;
    if (code === this.#last && this.#wanted) this.#found(code);
    this.#last = code;
  }
}
