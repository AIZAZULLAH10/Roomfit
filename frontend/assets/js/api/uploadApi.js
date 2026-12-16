import { ROUTES } from "../../../config.js";
import { apiFetch, apiUpload } from "./apiClient.js";

/**
 * Upload a room image. Returns the full UploadResponse from the backend.
 *
 * @param {File}   file
 * @param {string} category  room the recommendations are for
 * @param {{subcategory?: string, maxPrice?: number, color?: string,
 *          roomM?: [number, number, number|null], roomUnit?: "ft"|"m"}} [filters]
 *        `roomM` is the shopper's measured room (width, length, ceiling) in
 *        metres; furniture that cannot fit in it is left out. `roomUnit` is
 *        the unit it was typed in, kept so the scan can be described back
 *        in the shopper's own terms.
 *        The shopper's own constraints. They filter the recommendations
 *        rather than being scored, so a request for beige sofas under a
 *        budget never comes back with a grey armchair above it.
 * @param {{progressId?: string, onUploadProgress?: (fraction: number) => void,
 *          signal?: AbortSignal}} [opts]
 *        `progressId` lets the scanner poll fetchScanProgress() for the step
 *        the server has reached; `onUploadProgress` reports bytes sent.
 */
export function uploadImage(file, category = null, filters = {}, opts = {}) {
  const fd = new FormData();
  fd.append("file", file);
  if (category) fd.append("category", category);
  if (filters.subcategory) fd.append("subcategory", filters.subcategory);
  if (filters.maxPrice) fd.append("max_price", String(filters.maxPrice));
  if (filters.color) fd.append("color", filters.color);
  if (filters.roomM) {
    const [w, l, h] = filters.roomM;
    fd.append("room_width_m", w.toFixed(3));
    fd.append("room_length_m", l.toFixed(3));
    if (h) fd.append("room_height_m", h.toFixed(3));
    fd.append("room_unit", filters.roomUnit || "m");
  }
  if (opts.progressId) fd.append("progress_id", opts.progressId);
  // No Content-Type header — browser sets multipart boundary automatically.
  return apiUpload(ROUTES.upload, fd, {
    onUploadProgress: opts.onUploadProgress,
    signal: opts.signal,
  });
}

/**
 * The step a scan has reached: {stage, stages, done, failed}. Rejects with
 * status 404 while the server has not started that scan yet.
 */
export function fetchScanProgress(progressId) {
  return apiFetch(ROUTES.uploadProgress(progressId));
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
