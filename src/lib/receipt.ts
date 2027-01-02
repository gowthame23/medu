export interface ParsedReceipt {
  amount: string | null;
  date: string | null;
  reference: string | null;
  /** "HH:MM" (24-hour), when the text shows a time. */
  time: string | null;
}

const MONTHS: Record<string, number> = {
  jan: 1,
  january: 1,
  feb: 2,
  february: 2,
  mar: 3,
  march: 3,
  apr: 4,
  april: 4,
  may: 5,
  jun: 6,
  june: 6,
  jul: 7,
  july: 7,
  aug: 8,
  august: 8,
  sep: 9,
  sept: 9,
  september: 9,
  oct: 10,
  october: 10,
  nov: 11,
  november: 11,
  dec: 12,
  december: 12,
};

function isValidCalendarDate(year: number, month: number, day: number): boolean {
  if (year < 2000 || year > 2100 || month < 1 || month > 12 || day < 1) {
    return false;
  }
  const d = new Date(Date.UTC(year, month - 1, day));
  return (
    d.getUTCFullYear() === year &&
    d.getUTCMonth() === month - 1 &&
    d.getUTCDate() === day
  );
}

function formatIsoDate(year: number, month: number, day: number): string | null {
  if (!isValidCalendarDate(year, month, day)) return null;
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function normalizePositiveAmount(rawNumber: string): string | null {
  const noCommas = rawNumber.replace(/,/g, "").trim();
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(noCommas)) {
    return null;
  }
  const [rupeePart, paisePart = ""] = noCommas.split(".");
  const stripped = String(parseInt(rupeePart, 10));
  const paddedPaise = paisePart.padEnd(2, "0");
  const paiseValue = parseInt(stripped, 10) * 100 + parseInt(paddedPaise, 10);
  if (paiseValue <= 0) return null;
  return `${stripped}.${paddedPaise}`;
}

function extractAmount(text: string): string | null {
  // Match explicit currency prefixes (₹, Rs., INR) or amount labels first.
  const patterns = [
    /(?:amount\s*(?:paid|debited|received)?|total\s*(?:paid|amount)?|paid|debited)\s*[:\-]?\s*(?:₹|INR|Rs\.?)\s*([0-9][0-9,]*(?:\.\d{1,2})?)/i,
    /(?:₹|INR|Rs\.?)\s*([0-9][0-9,]*(?:\.\d{1,2})?)/i,
    /(?:amount\s*(?:paid|debited|received)|total\s*(?:paid|amount))\s*[:\-]\s*([0-9][0-9,]*(?:\.\d{1,2})?)/i,
  ];
  for (const re of patterns) {
    const match = text.match(re);
    if (match?.[1]) {
      const normalized = normalizePositiveAmount(match[1]);
      if (normalized) return normalized;
    }
  }
  return null;
}

function extractTime(text: string): string | null {
  const m = text.match(/\b([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?\s*([ap]\.?m\.?)?(?![\d:])/i);
  if (!m) return null;
  let hour = parseInt(m[1], 10);
  const half = m[3]?.[0].toLowerCase();
  if (half) {
    if (hour < 1 || hour > 12) return null;
    hour = (hour % 12) + (half === "p" ? 12 : 0);
  }
  return `${String(hour).padStart(2, "0")}:${m[2]}`;
}

function extractDate(text: string): string | null {
  // YYYY-MM-DD or YYYY/MM/DD
  const iso = text.match(/\b(20\d{2})[-\/](0?[1-9]|1[0-2])[-\/](0?[1-9]|[12]\d|3[01])\b/);
  if (iso) {
    return formatIsoDate(
      parseInt(iso[1], 10),
      parseInt(iso[2], 10),
      parseInt(iso[3], 10),
    );
  }

  // DD/MM/YYYY or DD-MM-YYYY
  const dmyNum = text.match(/\b(0?[1-9]|[12]\d|3[01])[-\/](0?[1-9]|1[0-2])[-\/](20\d{2})\b/);
  if (dmyNum) {
    return formatIsoDate(
      parseInt(dmyNum[3], 10),
      parseInt(dmyNum[2], 10),
      parseInt(dmyNum[1], 10),
    );
  }

  // 02 Jan 2027 or 2 January, 2027
  const dmyName = text.match(
    /\b(0?[1-9]|[12]\d|3[01])\s+([A-Za-z]{3,9}),?\s+(20\d{2})\b/,
  );
  if (dmyName) {
    const month = MONTHS[dmyName[2].toLowerCase()];
    if (month) {
      return formatIsoDate(
        parseInt(dmyName[3], 10),
        month,
        parseInt(dmyName[1], 10),
      );
    }
  }

  // Jan 02, 2027 or January 2 2027
  const mdyName = text.match(
    /\b([A-Za-z]{3,9})\s+(0?[1-9]|[12]\d|3[01]),?\s+(20\d{2})\b/,
  );
  if (mdyName) {
    const month = MONTHS[mdyName[1].toLowerCase()];
    if (month) {
      return formatIsoDate(
        parseInt(mdyName[3], 10),
        month,
        parseInt(mdyName[2], 10),
      );
    }
  }

  return null;
}

function extractReference(text: string): string | null {
  const refRegex =
    /(?:UTR(?:\s*(?:No\.?|Number|ID))?|UPI\s*(?:Transaction|Txn)?\s*(?:ID|Ref(?:erence)?(?:\s*No\.?)?)|(?:Transaction|Txn|Payment|Order|Receipt)\s*(?:ID|No\.?|Number|Ref(?:erence)?|#)|Ref(?:erence)?\s*(?:ID|No\.?|Number|#)?)\s*(?:is|[:\-])?\s*([A-Za-z0-9][A-Za-z0-9_-]{5,63})/gi;

  for (const match of text.matchAll(refRegex)) {
    const candidate = match[1]?.trim().replace(/[.,;:]+$/, "");
    // Require at least one digit so ordinary words after a keyword don't count.
    if (candidate && /\d/.test(candidate)) {
      return candidate.slice(0, 100);
    }
  }
  return null;
}

/**
 * Extract amount, date, and reference number from pasted UPI/bank/biller text
 * locally in the browser. Returns nulls when text does not clearly contain them.
 */
export function parseReceiptText(raw: string): ParsedReceipt {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { amount: null, date: null, reference: null, time: null };
  }
  return {
    amount: extractAmount(trimmed),
    date: extractDate(trimmed),
    reference: extractReference(trimmed),
    time: extractTime(trimmed),
  };
}
