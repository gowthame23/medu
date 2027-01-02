/**
 * Money arrives from the API as a string like "1234.50". These helpers work in
 * whole paise so sums never go through floating point.
 */
export function toPaise(amount: string): number {
  const [rupees, paise = ""] = amount.trim().split(".");
  return (
    parseInt(rupees || "0", 10) * 100 +
    parseInt(paise.padEnd(2, "0").slice(0, 2), 10)
  );
}

/** 250000000 paise -> "25,00,000.00" (Indian digit grouping). */
export function formatPaise(paise: number): string {
  const sign = paise < 0 ? "-" : "";
  const abs = Math.abs(paise);
  const rupees = Math.floor(abs / 100).toString();
  const last3 = rupees.slice(-3);
  const rest = rupees.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  const grouped = rest ? `${rest},${last3}` : last3;
  return `${sign}${grouped}.${String(abs % 100).padStart(2, "0")}`;
}

/** "2500000.00" -> "₹25,00,000.00" */
export function rupees(amount: string): string {
  return `₹${formatPaise(toPaise(amount))}`;
}

/** Validate positive rupee input without using floats (for API Decimal serialization). */
export function parsePositiveRupees(raw: string): string {
  const clean = raw.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) {
    throw new Error("Enter an amount like 499 or 499.50");
  }
  const [rupeePart, paisePart = ""] = clean.split(".");
  const normalized = `${rupeePart}.${paisePart.padEnd(2, "0")}`;
  if (toPaise(normalized) <= 0) {
    throw new Error("Amount must be greater than zero");
  }
  return normalized;
}
