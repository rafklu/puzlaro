/* The camera of this device: live picture and photos in the highest resolution it gives. */
const WANTED = { facingMode: 'environment', width: { ideal: 4096 }, height: { ideal: 3072 } };
const QUALITY = 0.92;
const TAKE_TIMEOUT = 5000;

export class Camera extends EventTarget {
  #wanted = false;
  #opening = false;
  #video;
  #canvas = document.createElement('canvas');
  #turn = Promise.resolve();
  #busy = 0;

  /* `video` must be on the page, because phones do not play a detached one. */
  constructor(video) {
    super();
    this.#video = video;
    this.stream = null;
    this.problem = null; // 'blocked', 'refused', 'missing' or 'broken'
    // A call or another app may take the camera away while the page is hidden.
    document.addEventListener('visibilitychange', () => { if (!document.hidden) this.#check(); });
  }

  get wanted() { return this.#wanted; }
  get working() { return Boolean(this.stream); }

  /* The live picture and its size, or null. */
  get picture() {
    const { videoWidth: width, videoHeight: height } = this.#video;
    return this.stream && width ? { source: this.#video, width, height } : null;
  }

  /* Turns the camera on or off, as the role of the device needs. */
  want(wanted) {
    if (wanted === this.#wanted) return;
    this.#wanted = wanted;
    if (wanted) this.open();
    else { this.problem = null; this.#stop(); }
  }

  async open() {
    if (this.#opening || this.stream) return;
    this.#opening = true;
    this.problem = null;
    this.#changed();
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new DOMException('', 'SecurityError');
      const stream = await navigator.mediaDevices.getUserMedia({ video: WANTED });
      this.#video.srcObject = stream;
      await this.#video.play();
      stream.getVideoTracks()[0].addEventListener('ended', () => { if (this.stream === stream) this.#broke(); });
      this.stream = stream;
      if (!this.#wanted) this.#stop();
    } catch (error) {
      this.problem = { SecurityError: 'blocked', NotAllowedError: 'refused', NotFoundError: 'missing' }[error.name] ?? 'broken';
    }
    this.#opening = false;
    this.#changed();
  }

  /* Returns { blob, width, height, at }, or null when it did not work out. Photos are taken one
     by one. `now()` tells the time of the brain. */
  take(now) {
    // Two waiting are enough: a third would show the same table.
    if (!this.stream || this.#busy >= 2) return Promise.resolve(null);
    this.#busy += 1;
    const photo = this.#turn.then(() => this.#sensorPhoto(now)).then(taken => taken ?? this.#frame(now))
      .catch(() => null).finally(() => { this.#busy -= 1; });
    this.#turn = photo;
    return photo;
  }

  /* Some phones give much more for a photo than for the live picture. */
  async #sensorPhoto(now) {
    const track = this.stream?.getVideoTracks()[0];
    if (!track || !('ImageCapture' in window)) return null;
    const attempt = async () => {
      const capture = new ImageCapture(track);
      const { imageWidth, imageHeight } = await capture.getPhotoCapabilities();
      const { videoWidth, videoHeight } = this.#video;
      if (!(imageWidth?.max * imageHeight?.max > videoWidth * videoHeight * 1.1)) return null;
      const at = now();
      const blob = await capture.takePhoto({ imageWidth: imageWidth.max, imageHeight: imageHeight.max });
      if (blob.type !== 'image/jpeg') return null;
      const picture = await createImageBitmap(blob);
      const { width, height } = picture;
      picture.close();
      return { blob, width, height, at };
    };
    const tooLong = new Promise(resolve => setTimeout(() => resolve(null), TAKE_TIMEOUT));
    return Promise.race([attempt().catch(() => null), tooLong]);
  }

  async #frame(now) {
    const { videoWidth: width, videoHeight: height } = this.#video;
    if (!this.stream || !width) return null;
    Object.assign(this.#canvas, { width, height });
    this.#canvas.getContext('2d').drawImage(this.#video, 0, 0);
    const at = now();
    const blob = await new Promise(resolve => this.#canvas.toBlob(resolve, 'image/jpeg', QUALITY));
    return blob && { blob, width, height, at };
  }

  #check() {
    if (!this.#wanted) return;
    if (this.stream?.getVideoTracks()[0].readyState === 'ended') this.#broke();
    else if (this.stream) this.#video.play().catch(() => this.#broke());
    else if (this.problem === 'broken') this.open();
  }

  #broke() {
    this.#stop();
    this.problem = 'broken';
    this.#changed();
    if (!document.hidden) this.open();
  }

  #stop() {
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    this.stream = null;
    this.#video.srcObject = null;
    this.#changed();
  }

  #changed() { this.dispatchEvent(new Event('change')); }
}
