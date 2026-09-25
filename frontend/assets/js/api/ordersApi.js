import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js?v=2";

export async function fetchPaymentInfo() {
  return apiFetch(ROUTES.paymentInfo);
}

export async function placeOrder({ name, email, phone, address, paymentMethod, paymentReference, items }) {
  return apiFetch(ROUTES.orders, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      customer_name: name,
      customer_email: email,
      customer_phone: phone,
      shipping_address: address,
      payment_method: paymentMethod,
      payment_reference: paymentMethod === "nayapay" ? paymentReference : null,
      items: items.map((i) => ({ product_id: i.id, quantity: i.quantity || 1 })),
    }),
  });
}

export async function fetchOrdersByPhone(phone) {
  return apiFetch(ROUTES.ordersByPhone(phone));
}
