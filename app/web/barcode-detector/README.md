# Reader of barcodes

Files of two npm packages, unchanged. No browser on an iPhone has a reader turned on, and this app downloads nothing from the internet for its pages.

| File | From | License |
|---|---|---|
| `ponyfill.js`, `zxing-exported.js` | [barcode-detector](https://github.com/Sec-ant/barcode-detector) 3.2.5, `dist/es` | MIT, `LICENSE` |
| `zxing_reader.wasm` | [zxing-wasm](https://github.com/Sec-ant/zxing-wasm) 3.1.8, `dist/reader` | MIT, `LICENSE`, with [zxing-cpp](https://github.com/zxing-cpp/zxing-cpp) under Apache 2.0, `LICENSE.zxing-cpp` |

Without the address of the `.wasm` file the library would download it from a CDN, so `app/web/reader.js` always gives it.
