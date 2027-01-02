/** Reads the text in a receipt image on this device; the image is not sent anywhere. */
export async function readReceiptImage(file: File): Promise<string> {
  const { createWorker, PSM } = await import("tesseract.js");
  const worker = await createWorker("eng", 1, {
    workerPath: "/ocr/worker.min.js",
    corePath: "/ocr",
    langPath: "/ocr",
    workerBlobURL: false,
  });
  try {
    let text = fixRupee((await worker.recognize(file)).data.text);
    if (!text.includes("₹")) {
      // A large amount on its own line is sometimes skipped; look for loose text too.
      await worker.setParameters({ tessedit_pageseg_mode: PSM.SPARSE_TEXT });
      text = fixRupee((await worker.recognize(file)).data.text) + "\n" + text;
    }
    return text;
  } finally {
    await worker.terminate();
  }
}

/**
 * The English reader has no ₹ sign: it shows "¥" or leaves it out. A single line
 * holding only a short number is taken to be the amount.
 */
export function fixRupee(raw: string): string {
  const text = raw.replace(/¥/g, "₹");
  if (/₹|\bRs\b|\bINR\b/i.test(text)) return text;
  const lines = text.split("\n");
  const bare = lines.filter((l) => /^\s*(\d{1,3}(,\d{2,3})+|\d{2,6})(\.\d{2})?\s*$/.test(l));
  // Two different numbers, or something that looks like a year, is too unsure.
  const values = new Set(bare.map((l) => l.trim()));
  const [only] = values;
  if (values.size !== 1 || /^20\d\d$/.test(only)) return text;
  return lines.map((l) => (l.trim() === only ? `₹${only}` : l)).join("\n");
}
