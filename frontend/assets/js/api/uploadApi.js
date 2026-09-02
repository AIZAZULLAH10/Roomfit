import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

/**
 * Upload a room image. Returns the full UploadResponse from the backend.
 * @param {File} file
 * @param {string|null} category - furniture category to get recommendations for
 */
export function uploadImage(file, category = null) {
  const fd = new FormData();
  fd.append("file", file);
  if (category) fd.append("category", category);
  // No Content-Type header — browser sets multipart boundary automatically.
  return apiFetch(ROUTES.upload, { method: "POST", body: fd });
}
