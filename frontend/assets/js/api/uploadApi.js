import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

/**
 * Upload a room image. Returns the full UploadResponse from the backend.
 *
 * @param {File}   file
 * @param {string} category  room the recommendations are for
 * @param {{subcategory?: string, maxPrice?: number, color?: string}} [filters]
 *        The shopper's own constraints. They filter the recommendations
 *        rather than being scored, so a request for beige sofas under a
 *        budget never comes back with a grey armchair above it.
 */
export function uploadImage(file, category = null, filters = {}) {
  const fd = new FormData();
  fd.append("file", file);
  if (category) fd.append("category", category);
  if (filters.subcategory) fd.append("subcategory", filters.subcategory);
  if (filters.maxPrice) fd.append("max_price", String(filters.maxPrice));
  if (filters.color) fd.append("color", filters.color);
  // No Content-Type header — browser sets multipart boundary automatically.
  return apiFetch(ROUTES.upload, { method: "POST", body: fd });
}

/**
 * Recut a scan's occlusion layer after the shopper moves the piece.
 *
 * @param {string} uploadId  the scan's `upload_id`
 * @param {number} x         where the piece now stands, in analysed-image pixels
 * @param {number} y
 * @returns {Promise<{occlusion_url: string|null}>}  null when nothing stands
 *          in front of that spot, or the scan is too old to recut
 */
export function refreshOcclusion(uploadId, x, y) {
  return apiFetch(ROUTES.occlusion, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, x, y }),
  });
}
