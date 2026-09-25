/**
 * 3D furniture stage — renders a GLB standing on the floor of the user's room
 * photo, seen from the camera that took the photo.
 *
 * The backend solves the real camera pose from the ArUco marker and returns it
 * in `scene_analysis.camera_pose` (glTF frame: +Y up, floor y=0, metres).
 * Because those orbit angles are expressed relative to the point the furniture
 * stands on, they can be handed to <model-viewer> directly: the model's own
 * origin sits at that floor point.
 *
 * This replaced an earlier 2D path that cut the product out of its catalog
 * photo and pasted it in. Segmentation failed often enough to ship visible
 * garbage, and a flat sprite cannot be rotated; a mesh has real alpha and real
 * geometry, so both problems disappear rather than being tuned around.
 *
 * Model size is not corrected here. The meshes are rescaled to their real
 * dimensions offline (scripts/rescale_models.py), because the only runtime
 * lever <model-viewer> offers is camera distance, and moving the camera to
 * resize a model also changes its perspective — furniture would read as
 * telephoto against a wide-angle room.
 */

const MODEL_VIEWER_SRC =
  "https://cdn.jsdelivr.net/npm/@google/model-viewer@3.5.0/dist/model-viewer.min.js";

let _loaderPromise = null;

/** Loads the model-viewer custom element once, shared across calls. */
export function ensureModelViewer() {
  if (_loaderPromise) return _loaderPromise;
  if (customElements.get("model-viewer")) {
    _loaderPromise = Promise.resolve(true);
    return _loaderPromise;
  }
  _loaderPromise = new Promise((resolve) => {
    const script = document.createElement("script");
    script.type = "module";
    script.src = MODEL_VIEWER_SRC;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.head.appendChild(script);
  });
  return _loaderPromise;
}

/**
 * Size the stage to match the room photo exactly.
 *
 * The 3D layer is absolutely positioned over the stage, so the two must agree
 * to the pixel or the model drifts away from the floor it was placed on.
 */
export function fitStageToImage(stageEl, roomImg) {
  if (!stageEl || !roomImg?.naturalWidth || !roomImg.naturalHeight) return;
  const wrap = stageEl.parentElement;
  const maxW = Math.max(1, wrap?.clientWidth || roomImg.naturalWidth);
  const maxH = Math.min(window.innerHeight * 0.72, 740);
  const scale = Math.min(maxW / roomImg.naturalWidth, maxH / roomImg.naturalHeight);
  const w = Math.max(1, Math.round(roomImg.naturalWidth * scale));
  const h = Math.max(1, Math.round(roomImg.naturalHeight * scale));
  roomImg.style.width = `${w}px`;
  roomImg.style.height = `${h}px`;
  stageEl.style.width = `${w}px`;
  stageEl.style.height = `${h}px`;
}

export function isPoseUsable(pose) {
  return Boolean(
    pose &&
      Number.isFinite(pose.orbit_radius_m) &&
      pose.orbit_radius_m > 0 &&
      Number.isFinite(pose.orbit_theta_deg) &&
      Number.isFinite(pose.orbit_phi_deg) &&
      Number.isFinite(pose.fov_deg),
  );
}

/**
 * @param {object}  opts
 * @param {Element} opts.stageEl  positioned container matching the room photo
 * @param {object}  opts.pose     camera_pose from the upload response
 */
export function bindModel3dStage({ stageEl, pose }) {
  if (!stageEl || !isPoseUsable(pose)) return null;

  const viewer = document.createElement("model-viewer");
  viewer.className = "staged-model3d";
  viewer.setAttribute("camera-target", "0m 0m 0m");
  viewer.setAttribute("field-of-view", `${pose.fov_deg}deg`);
  viewer.setAttribute("disable-zoom", "");
  viewer.setAttribute("interaction-prompt", "none");
  viewer.setAttribute("shadow-intensity", "1");
  viewer.setAttribute("shadow-softness", "0.9");
  viewer.setAttribute("exposure", "1");
  viewer.setAttribute("environment-image", "neutral");
  viewer.setAttribute("camera-controls", "");
  // Lock the vertical angle and distance: the floor only lines up with the
  // photo at the solved elevation, so only yaw is user-adjustable.
  viewer.setAttribute("min-camera-orbit", `-Infinity ${pose.orbit_phi_deg}deg ${pose.orbit_radius_m}m`);
  viewer.setAttribute("max-camera-orbit", `Infinity ${pose.orbit_phi_deg}deg ${pose.orbit_radius_m}m`);
  viewer.hidden = true;
  stageEl.appendChild(viewer);

  const baseTheta = pose.orbit_theta_deg;
  const basePhi = pose.orbit_phi_deg;
  const baseRadius = pose.orbit_radius_m;

  // <model-viewer> always draws camera-target at the centre of its own
  // viewport. The furniture stands on a specific patch of floor, which is
  // rarely the middle of the photo, so the whole layer is shifted by that
  // difference — otherwise the model appears to hover mid-frame.
  const [targetXPct, targetYPct] = pose.target_pixel_pct || [0.5, 0.5];

  viewer.style.transform =
    `translate(${((targetXPct - 0.5) * 100).toFixed(3)}%, ${((targetYPct - 0.5) * 100).toFixed(3)}%)`;

  let yaw = 0;
  const radius = baseRadius;
  let destroyed = false;

  function applyOrbit(animate) {
    if (destroyed) return;
    viewer.setAttribute("min-camera-orbit", `-Infinity ${basePhi}deg ${radius}m`);
    viewer.setAttribute("max-camera-orbit", `Infinity ${basePhi}deg ${radius}m`);
    const orbit = `${baseTheta + yaw}deg ${basePhi}deg ${radius}m`;
    if (!animate) viewer.setAttribute("interpolation-decay", "0");
    viewer.setAttribute("camera-orbit", orbit);
    if (!animate) {
      // Restore the default easing after the jump has been applied.
      requestAnimationFrame(() => viewer.removeAttribute("interpolation-decay"));
    }
  }

  return {
    async load(product) {
      if (destroyed) return false;
      const url = product?.model_url;
      if (!url) {
        viewer.hidden = true;
        return false;
      }
      const ok = await ensureModelViewer();
      if (!ok || destroyed) return false;

      yaw = 0;
      viewer.setAttribute("alt", product.name || "Furniture model");
      viewer.src = _resolveModelUrl(url);
      viewer.hidden = false;
      applyOrbit(false);
      return true;
    },
    rotate(delta = 30) {
      yaw += Number(delta) || 0;
      applyOrbit(true);
    },
    reset() {
      yaw = 0;
      applyOrbit(true);
    },
    relayout() {
      applyOrbit(false);
    },
    hide() {
      viewer.hidden = true;
    },
    destroy() {
      destroyed = true;
      viewer.remove();
    },
  };
}


/** Catalog URLs are stored "./assets/models/x.glb", relative to the site root. */
function _resolveModelUrl(url) {
  if (/^https?:\/\//i.test(url)) return url;
  return new URL(url.replace(/^\.\//, "../../../"), import.meta.url).href;
}
