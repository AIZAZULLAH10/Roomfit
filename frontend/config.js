// config.js — single source of truth for API URL
// Change this one line if the backend port ever changes.
export const API_BASE = "http://127.0.0.1:8000";

export const ROUTES = {
  products:         `${API_BASE}/api/products`,
  productCategories:`${API_BASE}/api/products/categories`,
  productById:  (id) => `${API_BASE}/api/products/${id}`,
  orders:           `${API_BASE}/api/orders`,
  ordersByPhone: (phone) => `${API_BASE}/api/orders/by-phone/${encodeURIComponent(phone)}`,
  upload:           `${API_BASE}/api/upload`,
  uploads:      (name) => `${API_BASE}/uploads/${name}`,
  processed:    (name) => `${API_BASE}/processed/${name}`,
};
