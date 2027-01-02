// Copies the receipt reader (Tesseract) into public/ocr so the browser loads it
// from Mend itself: the security policy blocks outside scripts.
import { cpSync, mkdirSync, readdirSync } from "node:fs";
import path from "node:path";

const out = path.join("public", "ocr");
mkdirSync(out, { recursive: true });

const copy = (from, name = path.basename(from)) => cpSync(from, path.join(out, name));

copy("node_modules/tesseract.js/dist/worker.min.js");
for (const file of readdirSync("node_modules/tesseract.js-core")) {
  if (/lstm.*\.wasm(\.js)?$/.test(file)) copy(path.join("node_modules/tesseract.js-core", file));
}
copy("node_modules/@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz");
