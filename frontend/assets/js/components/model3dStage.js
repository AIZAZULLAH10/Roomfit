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
 * The stage only *shows* a placement: an orbit (where the camera is, relative
 * to the floor point) plus a yaw (how far the piece is turned). Deciding where
 * the piece may go is placementControls.js's job; this module never checks a
 * floor or reads the pointer, so it also works on its own when a scan has no
 * floor geometry to move the piece with.
 *
 * This replaced an earlier 2D path that cut the product out of its catalog
 * photo and pasted it in. Segmentation failed often enough to ship visible
 * garbage, and a flat sprite cannot be rotated; a mesh has real alpha and real
 * geometry, so both problems disappear rather than being tuned around.
 *
 * Model size is not corrected here. The meshes are rescaled to their real
 * dimensions offline (scripts/build_catalog.py), because the only runtime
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
  // The lens must match the photo's exactly. <model-viewer> clamps the field
  // of view to its own limits (30deg by default) unless they are set too, and
  // a phone's ~46deg vertical view clamped to 30 drew furniture 1.5x too big.
  const fov = `${num(pose.fov_deg)}deg`;
  viewer.setAttribute("field-of-view", fov);
  viewer.setAttribute("min-field-of-view", fov);
  viewer.setAttribute("max-field-of-view", fov);
  viewer.setAttribute("disable-zoom", "");
  viewer.setAttribute("interaction-prompt", "none");
  viewer.setAttribute("shadow-intensity", "1");
  viewer.setAttribute("shadow-softness", "0.9");
  viewer.setAttribute("exposure", "1");
  viewer.setAttribute("environment-image", "neutral");
  // No `camera-controls`: a drag on the stage means whatever the placement
  // toggles say it means, and nothing at all when they are off.
  viewer.hidden = true;
  stageEl.appendChild(viewer);

  /** Where the backend placed the piece — what Reset returns to. */
  const home = Object.freeze({
    thetaDeg: pose.orbit_theta_deg,
    phiDeg: pose.orbit_phi_deg,
    radiusM: pose.orbit_radius_m,
    targetPct: pose.target_pixel_pct || [0.5, 0.5],
    yawDeg: facingYawDeg(pose.orbit_theta_deg),
  });
  let placement = { ...home };
  let destroyed = false;

  function apply(animate) {
    if (destroyed) return;
    const { thetaDeg, phiDeg, radiusM, targetPct, yawDeg } = placement;

    // Elevation and distance are locked: the floor only lines up with the
    // photo at the solved values, so only the yaw may differ from them.
    const phi = `${num(phiDeg)}deg`;
    const radius = `${num(radiusM)}m`;
    viewer.setAttribute("min-camera-orbit", `-Infinity ${phi} ${radius}`);
    viewer.setAttribute("max-camera-orbit", `Infinity ${phi} ${radius}`);

    // <model-viewer> always draws camera-target at the centre of its own
    // viewport. The furniture stands on a specific patch of floor, which is
    // rarely the middle of the photo, so the whole layer is shifted by that
    // difference — otherwise the model appears to hover mid-frame.
    const [xPct, yPct] = targetPct;
    viewer.style.transform =
      `translate(${((xPct - 0.5) * 100).toFixed(3)}%, ${((yPct - 0.5) * 100).toFixed(3)}%)`;

    // Turning the camera about the piece is how the piece is turned: the
    // room photo behind it does not move, so the two are indistinguishable.
    if (!animate) viewer.setAttribute("interpolation-decay", "0");
    viewer.setAttribute("camera-orbit", `${num(thetaDeg + yawDeg)}deg ${phi} ${radius}`);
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

      viewer.setAttribute("alt", product.name || "Furniture model");
      viewer.src = _resolveModelUrl(url);
      viewer.hidden = false;
      // A new piece starts facing the camera; a turn chosen for the last one
      // is not a property of this one.
      placement = { ...placement, yawDeg: facingYawDeg(placement.thetaDeg) };
      apply(false);
      return true;
    },
    /**
     * Show the piece at a new placement. Any field left out keeps its value.
     * @param {{thetaDeg?, phiDeg?, radiusM?, targetPct?, yawDeg?}} next
     */
    setPlacement(next, { animate = false } = {}) {
      placement = { ...placement, ...next };
      apply(animate);
    },
    /** Turn the piece by `delta` degrees, for callers with no floor to check. */
    rotate(delta = 30) {
      placement = { ...placement, yawDeg: placement.yawDeg + (Number(delta) || 0) };
      apply(true);
    },
    reset() {
      placement = { ...home };
      apply(true);
    },
    relayout() {
      apply(false);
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


/**
 * A number as <model-viewer> attributes need it.
 *
 * Its attribute parser silently rejects long decimals: "75.81804206091472deg"
 * is dropped and the elevation falls back to 180deg — the camera looking
 * straight up from beneath the floor, so every piece showed its underside.
 * Three decimals is a thousandth of a degree or a millimetre, far finer than
 * anything the pose is accurate to.
 */
function num(value) {
  return Number(Number(value).toFixed(3));
}

/**
 * The yaw that turns a piece to face the camera from an orbit of `thetaDeg`.
 *
 * glTF models face +Z, and <model-viewer> shows a model's front when the
 * camera's orbit angle is 0. The solved orbit is wherever the photographer
 * stood — usually behind the piece's +Z side, since the camera looks along
 * the floor — so with no correction every piece showed the shopper its back.
 * Turning by -theta brings the displayed angle to 0: front on.
 */
export function facingYawDeg(thetaDeg) {
  return -(Number(thetaDeg) || 0);
}

/** Catalog URLs are stored "./assets/models/x.glb", relative to the site root. */
function _resolveModelUrl(url) {
  if (/^https?:\/\//i.test(url)) return url;
  return new URL(url.replace(/^\.\//, "../../../"), import.meta.url).href;
}
