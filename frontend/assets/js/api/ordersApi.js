import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js?v=2";

export async function fetchPaymentInfo() {
  return apiFetch(ROUTES.paymentInfo);
}

export async function placeOrder({
  name,
  email,
  phone,
  address,
  paymentMethod,
  items,
  discountCode = null,
}) {
  return apiFetch(ROUTES.orders, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      customer_name: name,
      customer_email: email,
      customer_phone: phone,
      shipping_address: address,
      payment_method: paymentMethod,
      // Only the code. The server prices the cart and applies the coupon itself.
      ...(discountCode ? { discount_code: discountCode } : {}),
      items: items.map((i) => ({
        product_id: i.id,
        quantity: i.quantity || 1,
      })),
    }),
  });
}

/**
 * A Safepay checkout link for an order already placed. The backend reads the
 * amount from the order and creates the payment; nothing is sent from here.
 * Resolves to {checkout_url, payment_status, total_amount} (no link when the
 * order is already paid).
 */
export async function startSafepay(orderId, phone) {
  return apiFetch(ROUTES.safepayStart(orderId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    // The phone the order was placed with proves it is theirs. In the body,
    // never in the URL.
    body: JSON.stringify({ phone }),
  });
}

/** Where an order's Safepay payment stands: {status: "paid"|"pending"|"failed"|"closed", ...}. */
export async function fetchSafepayStatus(orderId, phone) {
  return apiFetch(ROUTES.safepayStatus(orderId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone }),
  });
}

/**
 * Remember, for this browser tab only, the phone an order was placed or
 * looked up with, so "Pay now" on the next page does not ask again. Never put
 * in a URL. Storage can be blocked, so every access is guarded.
 */
const PHONE_KEY = (orderId) => `srm_order_phone_${orderId}`;
export function rememberOrderPhone(orderId, phone) {
  try {
    sessionStorage.setItem(PHONE_KEY(orderId), String(phone));
  } catch {
    /* storage unavailable: the page will ask for the phone instead */
  }
}
export function recallOrderPhone(orderId) {
  try {
    return sessionStorage.getItem(PHONE_KEY(orderId)) || "";
  } catch {
    return "";
  }
}

/** One order's progress, looked up by its number AND the phone it was placed with. */
export async function trackOrder(orderId, phone) {
  return apiFetch(ROUTES.ordersTrack(orderId, phone));
}

/** The receipt of one order. POST so the phone travels in the body, not the URL. */
export async function fetchReceipt(orderId, phone) {
  return apiFetch(ROUTES.ordersReceipt(orderId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone }),
  });
}

/** What a coupon code would do to this cart, worked out by the server. */
export async function previewCoupon(code, items) {
  return apiFetch(ROUTES.couponPreview, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      code,
      items: items.map((i) => ({ product_id: Number(i.id), quantity: Number(i.quantity) || 1 })),
    }),
  });
}
