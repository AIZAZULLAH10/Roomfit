import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

/**
 * 3D room view API.
 *
 * Everything is in metres with the room's origin at the back-left floor
 * corner: +x toward the right wall, +y up, +z toward the camera (see
 * backend/app/services/room_3d_service.py).
 */

/**
 * Pre-filled back-wall corners for a scanned photo. With the room's size the
 * suggestion follows its real proportions (the top corners are often above
 * the photo, since phone shots cut off the ceiling).
 * @param {string} uploadId
 * @param {{unit?:string, width?:number, length?:number, height?:number}} [dims]
 * @returns {Promise<{corners:number[][], vanishing_point:number[], image_url:string, image_size:number[]}>}
 */
export function suggestCorners(uploadId, dims = {}) {
  const params = new URLSearchParams();
  if (dims.width && dims.height) {
    params.set("unit", dims.unit || "m");
    params.set("width", String(dims.width));
    params.set("height", String(dims.height));
    if (dims.length) params.set("length", String(dims.length));
  }
  const query = params.toString();
  return apiFetch(ROUTES.room3dSuggest(uploadId) + (query ? `?${query}` : ""));
}

/**
 * Build the textured room at real size.
 * @param {{upload_id:string, unit:"ft"|"m", width:number, length:number, height:number,
 *          back_wall_corners:number[][], vanishing_point?:number[]}} body
 */
export function buildRoom(body) {
  return apiFetch(ROUTES.room3d, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/**
 * Fill the zones with furniture that fits. With `zone_ids` only those zones
 * are arranged, working around the pieces in `fixed`.
 * @param {{upload_id:string, room:{width:number,length:number,height:number},
 *          zones:object[], openings:object[], category?:string,
 *          subcategories?:string[], exclude_product_ids?:number[],
 *          zone_ids?:string[], fixed?:object[]}} body
 */
export function autoLayout(body) {
  return apiFetch(ROUTES.layoutAuto, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/**
 * Products that physically fit each zone, best first, with the reason each
 * fits. A zone nothing fits comes back with no products and a `reason`.
 * @param {{upload_id:string, room:{width:number,length:number,height:number},
 *          zones:object[], openings:object[], category?:string,
 *          subcategories?:string[], per_zone?:number}} body
 * @returns {Promise<{zones:{zone_id:string, recommendations:object[], reason:string|null}[], note:string}>}
 */
export function recommendForZones(body) {
  return apiFetch(ROUTES.layoutRecommend, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** Zone fields the layout endpoints accept (they reject unknown shapes). */
export function zonePayload(zones) {
  return (zones || []).map(({ id, x, z, width_m, depth_m, source }) => ({
    id,
    x,
    z,
    width_m,
    depth_m,
    source: ["auto", "assumed", "manual"].includes(source) ? source : "auto",
  }));
}

/** Save the editor's whole state for this scan. */
export function saveLayout(uploadId, layout) {
  return apiFetch(ROUTES.layoutSaved(uploadId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ layout }),
  });
}

/** A previously saved layout, or null when there is none. */
export async function loadLayout(uploadId) {
  try {
    const res = await apiFetch(ROUTES.layoutSaved(uploadId));
    return res?.layout ?? null;
  } catch {
    return null;
  }
}
