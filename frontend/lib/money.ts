/** Money helpers. Amounts travel as integers in the currency's minor unit (see the API's
 * `currency_exponent`: 2 for USD/EUR, 0 for XAF/XOF), so no floating-point money math. */

export function formatMoney(minor: number, currency: string, exponent: number, locale: string) {
  const value = minor / 10 ** exponent;
  try {
    return new Intl.NumberFormat(locale, {
      style: "currency",
      currency,
      minimumFractionDigits: exponent,
      maximumFractionDigits: exponent,
    }).format(value);
  } catch {
    return `${value.toFixed(exponent)} ${currency}`;
  }
}

/**
 * "1,234.50" / "1 234,5" / "50.000" → minor units; null when not a valid non-negative amount.
 * The last "," or "." is the decimal separator only when the digits after it fit the
 * currency's minor unit; otherwise it is a thousands separator (so "50.000" XAF = 50000).
 */
export function parseMoney(input: string, exponent: number): number | null {
  const cleaned = input.trim().replace(/[\s  ']/g, "");
  if (!/^[\d.,]+$/.test(cleaned)) return null;
  let whole = cleaned;
  let fraction = "";
  const lastSeparator = Math.max(cleaned.lastIndexOf("."), cleaned.lastIndexOf(","));
  if (lastSeparator >= 0) {
    const tail = cleaned.slice(lastSeparator + 1);
    if (exponent > 0 && tail.length >= 1 && tail.length <= exponent) {
      whole = cleaned.slice(0, lastSeparator);
      fraction = tail;
    }
  }
  whole = whole.replace(/[.,]/g, "") || "0";
  if (!/^\d+$/.test(whole)) return null;
  const minor = Number(whole) * 10 ** exponent + Number(fraction.padEnd(exponent, "0") || "0");
  return Number.isSafeInteger(minor) ? minor : null;
}

/** Minor-unit exponent for a currency before an invoice exists (mirrors apps/billing/money.py). */
export function currencyExponent(currency: string): number {
  const code = currency.toUpperCase();
  if (["XAF", "XOF", "JPY", "KRW", "VND", "CLP", "PYG", "UGX", "RWF", "GNF", "KMF", "DJF", "XPF"].includes(code)) {
    return 0;
  }
  if (["BHD", "KWD", "OMR", "TND", "JOD", "IQD", "LYD"].includes(code)) return 3;
  return 2;
}
