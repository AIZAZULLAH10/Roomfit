import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

/**
 * Upload a room image. Returns the full UploadResponse from the backend.
 * @param {File} file
 */
export function uploadImage(file) {
  const fd = new FormData();
  fd.append("file", file);
  // No Content-Type header — browser sets multipart boundary automatically.
  return apiFetch(ROUTES.upload, { method: "POST", body: fd });
}
