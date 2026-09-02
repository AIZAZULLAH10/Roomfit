import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

export async function placeOrder({ name, email, phone, paymentMethod, items }) {
  return apiFetch(ROUTES.orders, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      customer_name: name,
      customer_email: email,
      customer_phone: phone,
      payment_method: paymentMethod,
      items: items.map((i) => ({ product_id: i.id, quantity: i.quantity || 1 })),
    }),
  });
}

export async function fetchOrdersByPhone(phone) {
  return apiFetch(ROUTES.ordersByPhone(phone));
}
