// config.js — single source of truth for API URL
// Change this one line if the backend port ever changes.
export const API_BASE = "http://127.0.0.1:8000";

export const ROUTES = {
  products:         `${API_BASE}/api/products`,
  productCategories:`${API_BASE}/api/products/categories`,
  productById:  (id) => `${API_BASE}/api/products/${id}`,
  orders:           `${API_BASE}/api/orders`,
  ordersByPhone: (phone) => `${API_BASE}/api/orders/by-phone/${encodeURIComponent(phone)}`,
  adminLogin:       `${API_BASE}/api/admin/login`,
  adminStats:       `${API_BASE}/api/admin/stats`,
  adminOrders:      `${API_BASE}/api/admin/orders`,
  adminOrder:   (id) => `${API_BASE}/api/admin/orders/${id}`,
  adminProducts:    `${API_BASE}/api/admin/products`,
  adminProduct: (id) => `${API_BASE}/api/admin/products/${id}`,
  adminAnalytics:   `${API_BASE}/api/admin/analytics`,
  adminOrderPayment: (id) => `${API_BASE}/api/admin/orders/${id}/payment`,
  paymentInfo:      `${API_BASE}/api/orders/payment-info`,
  // A page, not JSON: the browser is sent here and on to JazzCash.
  jazzcashStart: (orderId) => `${API_BASE}/api/payment/jazzcash/${encodeURIComponent(orderId)}`,
  adminReviews:     `${API_BASE}/api/admin/reviews`,
  adminReview:  (id) => `${API_BASE}/api/admin/reviews/${id}`,
  featuredReviews:  `${API_BASE}/api/reviews/featured`,
  productReviews: (id) => `${API_BASE}/api/products/${id}/reviews`,
  upload:           `${API_BASE}/api/upload`,
  occlusion:        `${API_BASE}/api/occlusion`,
  uploads:      (name) => `${API_BASE}/uploads/${name}`,
  processed:    (name) => `${API_BASE}/processed/${name}`,
};
