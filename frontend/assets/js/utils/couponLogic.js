/**
 * couponLogic.js — the browser's small share of UC-12, with no DOM in it.
 *
 * The browser never calculates a discount. It sends the typed code and the
 * cart's product ids and quantities; the server prices the cart, applies the
 * coupon and answers with the numbers, which are only displayed. The one
 * thing done here is the same format check as the server's (3-32 letters,
 * digits or hyphens), so an obviously malformed code gets the standard
 * message without a request.
 */

export const INVALID_MESSAGE = "Invalid coupon code";
export const LIMITED_MESSAGE = "Too many attempts. Please wait a few minutes and try again.";
export const UNAVAILABLE_MESSAGE = "Could not check the code right now. Please try again.";

const CODE = /^[A-Za-z0-9-]{3,32}$/;

/** Upper-case code when it could be a coupon code, otherwise null. */
export function normalizeCode(raw) {
  if (typeof raw !== "string") return null;
  const text = raw.trim();
  return CODE.test(text) ? text.toUpperCase() : null;
}

/** What the server needs to price the cart: ids and quantities only. */
export function couponItems(items) {
  return (items || []).map((i) => ({ product_id: Number(i.id), quantity: Number(i.quantity) || 1 }));
}

/** Whole rupees plain, paisa shown when there are any ("Rs. 40,500.55"). */
export function formatRs(n) {
  const v = Number(n);
  const whole = Math.round(v * 100) % 100 === 0;
  return `Rs. ${v.toLocaleString("en-PK", {
    minimumFractionDigits: whole ? 0 : 2,
    maximumFractionDigits: whole ? 0 : 2,
  })}`;
}

/** The message to show for a failed preview/order. Never claims "invalid" when the server was not reached. */
export function couponErrorMessage(err) {
  const status = Number(err?.status) || 0;
  if (status === 400 && err?.message === INVALID_MESSAGE) return INVALID_MESSAGE;
  if (status === 429) return LIMITED_MESSAGE;
  return UNAVAILABLE_MESSAGE;
}

/** The server's preview as the page keeps it, or null when it is not a usable answer. */
export function toCoupon(res) {
  if (!res || typeof res !== "object") return null;
  const discount = Number(res.discount_amount);
  const total = Number(res.total);
  if (!res.code || !Number.isFinite(discount) || !Number.isFinite(total)) return null;
  return { code: String(res.code), subtotal: Number(res.subtotal), discount, total };
}
