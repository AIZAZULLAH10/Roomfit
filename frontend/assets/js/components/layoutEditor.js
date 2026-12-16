/**
 * layoutEditor.js — the interactive furniture layout in the 3D room.
 *
 * One state object is the single source of truth:
 *
 *     { room: {width, length, height}, openings: [...], zones: [...], placements: [...] }
 *
 * Every change goes through `commit(mutator)`, which snapshots the state for
 * undo, applies the change and re-renders the scene from state. Nothing in
 * the scene is ever edited directly, so what auto-arrange, the summary bar
 * and "Save" see is always what is on screen.
 *
 * Furniture is drawn at real size: a coloured box with a floating name/price
 * label, swapped for the product's GLB model (scaled to the same dimensions)
 * when it loads. The box stays as an invisible hit target either way, so a
 * model's thin legs never make it hard to grab.
 *
 * Interactions (furniture mode):
 *   click / tap      select (highlighted outline)
 *   drag             move across the floor; outline green where it may stand,
 *                    red where it may not; dropped on red, it snaps back
 *   rotate / delete / replace / add   through the methods below
 *
 * Fit checks are the pure functions in utils/layoutGeometry.js, the same
 * rules the backend arranger uses.
 */

import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createZoneEditor } from "./zoneEditor.js";
import { FT_PER_M, uniformModelScale } from "../utils/roomViewMath.js";
import {
  checkPlacement,
  clampToRoom,
  findFreeSpot,
  fitsZone,
  footprint,
  footprintSize,
  placementConflicts,
  round3,
  zoneAfterMove,
  zoneContaining,
} from "../utils/layoutGeometry.js";

const OUTLINE = { selected: 0xe3c68f, valid: 0x7ed957, invalid: 0xff5a4a };
const HISTORY_LIMIT = 50;
/** Pointer travel (CSS px) before a press on a piece becomes a drag. */
const DRAG_THRESHOLD_PX = 4;

/** Warm wood and fabric tones, picked per subcategory. No greens: the
 *  zones on the floor are green, and a green box read as part of a zone. */
const PALETTE = [
  0xb08968, 0x8d6e63, 0xa1887f, 0x9c7f4b, 0xd2b48c, 0x8b7d72, 0xc29d6b,
  0x8a6f5a, 0xb5a597, 0xa47551,
];

/**
 * @param {object}   opts
 * @param {object}   opts.viewer      from createRoom3dViewer()
 * @param {object}   opts.initial     { room, openings, zones, placements }
 * @param {Function} [opts.onChange]  (state) => void after every change
 * @param {Function} [opts.onSelect]  (placement|null) => void
 * @param {Function} [opts.onZoneSelect] (zone|null) => void
 * @param {Function} [opts.onBlocked] (message) => void when a change is refused
 * @param {Function} opts.resolveAsset  (relativeUrl) => absolute URL
 */
export function createLayoutEditor({
  viewer,
  initial,
  resolveAsset,
  onChange = () => {},
  onSelect = () => {},
  onZoneSelect = () => {},
  onBlocked = () => {},
}) {
  const { THREE, furnitureGroup, renderer } = viewer;
  let state = clone(initial);
  const history = [];
  let mode = "furniture";
  let selectedId = null;
  let drag = null;
  const entries = new Map(); // placement_id -> scene entry
  const loader = new GLTFLoader();
  const modelCache = new Map(); // url -> Promise<THREE.Object3D|null>

  const zoneEditor = createZoneEditor({
    viewer,
    getState: () => state,
    commit,
    onSelect: onZoneSelect,
    onBlocked,
  });

  // ── State ─────────────────────────────────────────────────────────────

  function commit(mutator, label = "Edit") {
    history.push({ label, snapshot: clone(state) });
    if (history.length > HISTORY_LIMIT) history.shift();
    mutator(state);
    renderAll();
    onChange(state);
  }

  function undo() {
    const last = history.pop();
    if (!last) return null;
    state = last.snapshot;
    if (selectedId && !placementById(selectedId)) select(null);
    renderAll();
    onChange(state);
    return last.label;
  }

  function renderAll() {
    zoneEditor.render();
    syncFurniture();
    viewer.invalidate?.();
  }

  function placementById(id) {
    return state.placements.find((p) => p.placement_id === id) || null;
  }

  function nextPlacementId() {
    const used = new Set(state.placements.map((p) => p.placement_id));
    for (let i = 1; ; i++) if (!used.has(`f${i}`)) return `f${i}`;
  }

  // ── Furniture rendering ───────────────────────────────────────────────

  function syncFurniture() {
    const ids = new Set(state.placements.map((p) => p.placement_id));
    const bad = new Set(placementConflicts(state).map((c) => c.placement_id));
    for (const [id, e] of entries) {
      if (!ids.has(id)) {
        disposeEntry(e);
        entries.delete(id);
      }
    }
    for (const p of state.placements) {
      let e = entries.get(p.placement_id);
      if (!e || e.productId !== p.product_id) {
        if (e) disposeEntry(e);
        e = createEntry(p);
        entries.set(p.placement_id, e);
      }
      // A piece left invalid by a zone edit stays red until it is moved,
      // replaced or removed — never silently kept as if it fitted.
      e.invalid = bad.has(p.placement_id);
      placeEntry(e, p, p);
      setOutline(e, p.placement_id === selectedId ? "selected" : null);
    }
  }

  /** Move a piece to the nearest valid spot (its zone first). False if none. */
  function relocate(id) {
    const p = placementById(id);
    if (!p) return false;
    const others = {
      ...state,
      placements: state.placements.filter((q) => q.placement_id !== id),
    };
    const zone = state.zones.find((z) => z.id === p.zone_id) || null;
    const probe = { ...p, zone_id: null };
    const spot =
      findFreeSpot(others, probe, zone) ||
      state.zones.map((z) => findFreeSpot(others, probe, z)).find(Boolean);
    if (!spot) {
      onBlocked(`There is no free spot left for the ${p.name}.`);
      return false;
    }
    const zoneId = zoneContaining(state, footprint(p, spot))?.id ?? null;
    commit((s) => {
      Object.assign(
        s.placements.find((q) => q.placement_id === id),
        {
          x: spot.x,
          z: spot.z,
          rotation_deg: spot.rotation_deg,
          zone_id: zoneId,
        },
      );
    }, "Reposition");
    return true;
  }

  function removePlacement(id) {
    if (!placementById(id)) return false;
    commit((s) => {
      s.placements = s.placements.filter((p) => p.placement_id !== id);
    }, "Delete");
    if (selectedId === id) select(null);
    return true;
  }

  function createEntry(p) {
    const group = new THREE.Group();
    const w = p.width_m,
      h = p.height_m,
      d = p.depth_m;

    // The size box: the piece's exact catalogue footprint and height. It is
    // drawn as a see-through placeholder (never a solid block that could pass
    // for furniture) until the product's 3D model replaces it, and stays as
    // one, with a "size box" tag, when there is no model.
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(w, h, d),
      new THREE.MeshStandardMaterial({
        color: colourFor(p.subcategory),
        roughness: 0.9,
        transparent: true,
        opacity: 0.35,
        depthWrite: false,
      }),
    );
    box.position.y = h / 2; // base on the floor (y = 0), never floating or sunk
    box.userData.placementId = p.placement_id;
    const edges = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(w, h, d)),
      new THREE.LineDashedMaterial({
        color: 0x5b4636,
        dashSize: 0.06,
        gapSize: 0.04,
      }),
    );
    edges.computeLineDistances();
    edges.position.y = h / 2;

    const outline = new THREE.LineSegments(
      new THREE.EdgesGeometry(
        new THREE.BoxGeometry(w + 0.02, h + 0.02, d + 0.02),
      ),
      new THREE.LineBasicMaterial({
        color: OUTLINE.selected,
        depthTest: false,
      }),
    );
    outline.position.y = h / 2;
    outline.renderOrder = 10;
    outline.visible = false;

    // A wedge on the floor marks the front, so a turn is readable on a box.
    const front = new THREE.Mesh(
      new THREE.ConeGeometry(
        Math.min(w, d) * 0.12,
        Math.min(w, d) * 0.2,
        3,
      ).rotateX(Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.55,
      }),
    );
    front.position.set(0, 0.02, d / 2 + Math.min(w, d) * 0.12);

    // Shown only when the piece is hovered or selected, above its top, so it
    // never sits over the furniture or crowds a room with many pieces.
    const label = viewer.makeLabel("", "room3d__tag room3d__tag--item");
    label.position.set(0, h + 0.18, 0);

    group.add(box, edges, outline, front, label);
    furnitureGroup.add(group);
    const entry = {
      group,
      box,
      edges,
      outline,
      front,
      label,
      productId: p.product_id,
      status: p.model_url ? "loading" : "box",
    };
    loadModel(entry, p);
    return entry;
  }

  function placeEntry(e, p, at) {
    e.group.position.set(at.x, 0, at.z);
    e.group.rotation.y = ((at.rotation_deg ?? p.rotation_deg) * Math.PI) / 180;
    // An estimated catalogue size is marked "≈", never shown as exact.
    const approx = p.dims_source === "estimated" ? "≈ " : "";
    e.label.element.innerHTML =
      `<strong>${esc(p.name)}</strong>` +
      `<small>${approx}${sizeText(p, viewer.unit)}</small>` +
      `<span>Rs ${formatPrice(p.price)}</span>` +
      (e.status === "model"
        ? ""
        : `<em>${e.status === "loading" ? "loading 3D model…" : "size box: no 3D model"}</em>`) +
      // Shown alone as a small chip while the piece is not hovered or
      // selected; the reason is on its card and in the lists.
      `<b class="room3d__warn">⚠ Doesn’t fit here</b>`;
  }

  /**
   * Outline and label state. A piece that does not fit where it stands
   * (e.invalid) stays red whatever else happens — selecting another piece
   * or this one never makes it look valid. Only a drag preview ("valid")
   * overrides it, to show the new spot would fit.
   */
  function setOutline(e, kind) {
    if (!kind && e.invalid) kind = "invalid";
    e.outline.visible = Boolean(kind);
    if (kind)
      e.outline.material.color.setHex(
        OUTLINE[kind === "selected" && e.invalid ? "invalid" : kind],
      );
    e.label.element.classList.toggle("is-selected", kind === "selected");
    e.label.element.classList.toggle(
      "is-invalid",
      kind === "invalid" || (kind === "selected" && Boolean(e.invalid)),
    );
  }

  let hoveredId = null;
  function setHover(id) {
    if (id === hoveredId) return;
    entries.get(hoveredId)?.label.element.classList.remove("is-hover");
    hoveredId = id;
    entries.get(id)?.label.element.classList.add("is-hover");
    viewer.invalidate?.();
  }

  function disposeEntry(e) {
    furnitureGroup.remove(e.group);
    e.group.traverse((o) => {
      if (o.userData?.sharedModel) return;
      o.geometry?.dispose?.();
      if (Array.isArray(o.material)) o.material.forEach((m) => m.dispose?.());
      else o.material?.dispose?.();
    });
    e.label.element.remove();
    e.disposed = true;
  }

  /**
   * Swap the size box for the product's model at its real size.
   *
   * One uniform scale (the smallest axis ratio), never a per-axis stretch: a
   * model is never distorted to fit, and never exceeds the catalogue size the
   * fit checks used. The model is scaled once here and nowhere else — the
   * group above it carries no scale. Its base is moved to y = 0 so it stands
   * on the floor, and it is centred on the footprint.
   */
  function loadModel(entry, p) {
    if (!p.model_url) return;
    const url = resolveAsset(p.model_url);
    if (!modelCache.has(url)) {
      modelCache.set(
        url,
        new Promise((resolve) => {
          loader.load(
            url,
            (gltf) => resolve(gltf.scene),
            undefined,
            () => resolve(null),
          );
        }),
      );
    }
    modelCache.get(url).then((source) => {
      if (entry.disposed) return;
      const finish = (status) => {
        entry.status = status;
        const current = placementById(
          [...entries].find(([, e]) => e === entry)?.[0],
        );
        if (current) placeEntry(entry, current, current);
      };
      if (!source) {
        finish("box");
        return;
      }
      const model = source.clone(true);
      const box = new THREE.Box3().setFromObject(model);
      const size = box.getSize(new THREE.Vector3());
      const { scale, mismatch } = uniformModelScale(
        [size.x, size.y, size.z],
        [p.width_m, p.height_m, p.depth_m],
      );
      if (!(scale > 0)) {
        finish("box");
        return;
      }
      if (mismatch > 0.08) {
        console.warn(
          `${p.name}: model proportions differ from the catalogue size by ${(mismatch * 100).toFixed(0)}%; shown at true proportions, within the catalogue box.`,
        );
      }
      model.scale.setScalar(scale);
      const scaled = new THREE.Box3().setFromObject(model);
      const centre = scaled.getCenter(new THREE.Vector3());
      model.position.set(-centre.x, -scaled.min.y, -centre.z);
      model.traverse((o) => {
        if (o.isMesh) {
          o.castShadow = true;
          o.receiveShadow = true;
        }
      });
      // Keep the box as an invisible hit target: easier to grab than legs.
      entry.box.material.opacity = 0;
      entry.edges.visible = false;
      entry.front.visible = false;
      entry.group.add(model);
      finish("model");
      viewer.invalidate?.();
    });
  }

  // ── Selection and dragging ────────────────────────────────────────────

  function select(id) {
    selectedId = id;
    for (const [pid, e] of entries)
      setOutline(e, pid === id ? "selected" : null);
    onSelect(id ? placementById(id) : null);
  }

  /** Hit boxes of the pieces on screen; hidden furniture cannot be grabbed. */
  function pickable() {
    return viewer.isShown?.("furniture") === false
      ? []
      : [...entries.values()].map((e) => e.box);
  }

  function onPointerDown(evt) {
    if (mode !== "furniture" || evt.button > 0) return;
    const hit = pickable().length ? viewer.pick(evt, pickable()) : null;
    if (!hit) {
      // Empty space: leave it to OrbitControls. Deselect only on a click,
      // not when the shopper is orbiting.
      drag = { kind: "maybe-deselect", x: evt.clientX, y: evt.clientY };
      return;
    }
    const id = hit.object.userData.placementId;
    const p = placementById(id);
    const floor = viewer.floorPoint(evt);
    if (!p || !floor) return;
    select(id);
    drag = {
      kind: "piece",
      id,
      started: false,
      x: evt.clientX,
      y: evt.clientY,
      offset: { x: floor.x - p.x, z: floor.z - p.z },
      at: { x: p.x, z: p.z, rotation_deg: p.rotation_deg },
      valid: true,
      reason: "",
    };
    evt.stopImmediatePropagation();
    viewer.setControlsEnabled(false);
    renderer.domElement.setPointerCapture?.(evt.pointerId);
  }

  function onPointerMove(evt) {
    if (!drag && mode === "furniture") {
      const hit = pickable().length ? viewer.pick(evt, pickable()) : null;
      setHover(hit?.object.userData.placementId ?? null);
      return;
    }
    if (!drag || drag.kind !== "piece") return;
    if (
      !drag.started &&
      Math.hypot(evt.clientX - drag.x, evt.clientY - drag.y) < DRAG_THRESHOLD_PX
    )
      return;
    drag.started = true;
    const p = placementById(drag.id);
    const floor = viewer.floorPoint(evt);
    if (!p || !floor) return;
    const at = clampToRoom(
      p,
      {
        x: floor.x - drag.offset.x,
        z: floor.z - drag.offset.z,
        rotation_deg: p.rotation_deg,
      },
      state.room,
    );
    const check = checkPlacement(state, p, at, { free: true });
    drag.at = at;
    drag.valid = check.ok;
    drag.reason = check.reason;
    const e = entries.get(drag.id);
    placeEntry(e, p, at);
    setOutline(e, check.ok ? "valid" : "invalid");
  }

  function onPointerUp(evt) {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (d.kind === "maybe-deselect") {
      // A click (not an orbit) on the floor: deselect the piece, and select
      // the highlighted empty space under the pointer, or none.
      if (
        Math.hypot(evt.clientX - d.x, evt.clientY - d.y) < DRAG_THRESHOLD_PX
      ) {
        select(null);
        const zoneId = zoneEditor.zoneAt(evt);
        if (zoneId !== (zoneEditor.selected?.id ?? null))
          zoneEditor.select(zoneId);
      }
      return;
    }
    renderer.domElement.releasePointerCapture?.(evt.pointerId);
    viewer.setControlsEnabled(true);
    const p = placementById(d.id);
    if (!p) return;
    if (!d.started) {
      setOutline(entries.get(d.id), "selected");
      return;
    }
    if (!d.valid) {
      // Snap back to the last position that was allowed.
      placeEntry(entries.get(d.id), p, p);
      setOutline(entries.get(d.id), "selected");
      onBlocked(d.reason || "It does not fit there.");
      return;
    }
    commit((s) => {
      const q = s.placements.find((x) => x.placement_id === d.id);
      Object.assign(q, {
        x: round3(d.at.x),
        z: round3(d.at.z),
        zone_id: zoneAfterMove(s, q, d.at),
      });
    }, "Move");
    select(d.id);
  }

  const el = renderer.domElement;
  el.addEventListener("pointerdown", onPointerDown, true);
  el.addEventListener("pointermove", onPointerMove, true);
  el.addEventListener("pointerup", onPointerUp, true);
  el.addEventListener("pointercancel", onPointerUp, true);

  function onKey(evt) {
    if (mode !== "furniture" || !selectedId) return;
    if (/input|select|textarea/i.test(evt.target?.tagName || "")) return;
    if (evt.key === "Delete" || evt.key === "Backspace") {
      deleteSelected();
      evt.preventDefault();
    }
    if (evt.key === "r" || evt.key === "R") rotateSelected(90);
  }
  window.addEventListener("keydown", onKey);

  // ── Actions ───────────────────────────────────────────────────────────

  /** Quarter turn by default; `delta` (degrees) turns the other way when negative. */
  function rotateSelected(delta = 90) {
    const p = placementById(selectedId);
    if (!p) return false;
    const rotation_deg = normDeg(p.rotation_deg + delta);
    const at = clampToRoom(p, { x: p.x, z: p.z, rotation_deg }, state.room);
    const check = checkPlacement(state, p, at, { free: true });
    if (!check.ok) {
      onBlocked(`No room to turn it here. ${check.reason}`);
      return false;
    }
    commit((s) => {
      const q = s.placements.find((x) => x.placement_id === p.placement_id);
      Object.assign(q, {
        rotation_deg,
        x: round3(at.x),
        z: round3(at.z),
        zone_id: zoneAfterMove(s, q, at),
      });
    }, "Rotate");
    select(p.placement_id);
    return true;
  }

  function deleteSelected() {
    const id = selectedId;
    if (!id) return false;
    commit((s) => {
      s.placements = s.placements.filter((p) => p.placement_id !== id);
    }, "Delete");
    select(null);
    return true;
  }

  /** Same-type products that fit where the selected piece stands now. */
  function alternativesFor(catalog) {
    const p = placementById(selectedId);
    if (!p) return [];
    return catalog
      .filter(
        (c) =>
          c.subcategory === p.subcategory &&
          c.id !== p.product_id &&
          hasSize(c),
      )
      .map((c) => ({
        product: c,
        candidate: {
          ...asPlacement(c, p, p.zone_id),
          placement_id: p.placement_id,
        },
      }))
      .filter(({ candidate }) => checkPlacement(state, candidate).ok)
      .sort(
        (a, b) =>
          Math.abs(area(a.candidate) - area(p)) -
            Math.abs(area(b.candidate) - area(p)) ||
          a.product.price - b.product.price,
      )
      .map(({ product }) => product);
  }

  function replaceSelected(product) {
    const p = placementById(selectedId);
    if (!p || !hasSize(product)) return false;
    const next = {
      ...asPlacement(product, p, p.zone_id),
      placement_id: p.placement_id,
    };
    const check = checkPlacement(state, next);
    if (!check.ok) {
      onBlocked(check.reason);
      return false;
    }
    commit((s) => {
      const i = s.placements.findIndex(
        (q) => q.placement_id === p.placement_id,
      );
      s.placements[i] = next;
    }, "Replace");
    select(p.placement_id);
    return true;
  }

  /** Add a catalog product at the first free spot (selected zone first). */
  function addProduct(product, zone = zoneEditor.selected) {
    if (!hasSize(product)) {
      onBlocked("This product has no size on record.");
      return false;
    }
    const probe = asPlacement(product, { x: 0, z: 0, rotation_deg: 0 }, null);
    const spot = findFreeSpot(state, probe, zone);
    if (!spot) {
      onBlocked(`There is no free spot big enough for the ${product.name}.`);
      return false;
    }
    const placement = {
      ...asPlacement(product, spot, zoneAt(state, spot)),
      placement_id: nextPlacementId(),
    };
    commit((s) => {
      s.placements.push(placement);
    }, "Add");
    select(placement.placement_id);
    return true;
  }

  return {
    get state() {
      return state;
    },
    get mode() {
      return mode;
    },
    get selected() {
      return placementById(selectedId);
    },
    get selectedZone() {
      return zoneEditor.selected;
    },
    canUndo: () => history.length > 0,
    setMode(next) {
      mode = next;
      select(null);
      zoneEditor.setEnabled(next === "zones");
      // Zones are drawn top-down: a left drag draws a zone instead of orbiting.
      viewer.controls.enableRotate = next !== "zones";
    },
    /** Replace every placement (auto-arrange), as one undoable step. */
    setPlacements(placements, label = "Auto-arrange") {
      select(null);
      commit((s) => {
        s.placements = clone(placements);
      }, label);
    },
    render: renderAll,
    undo,
    select,
    rotateSelected,
    deleteSelected,
    deleteSelectedZone: () => zoneEditor.deleteSelected(),
    alternativesFor,
    replaceSelected,
    addProduct,
    relocate,
    removePlacement,
    /**
     * Move a piece to `at` ({x, z}, optionally rotation_deg in degrees) after
     * the same checks a drag gets; the floor plan and the photo use this, so
     * every view edits one state. False if refused.
     */
    moveTo(id, at) {
      const p = placementById(id);
      if (!p) return false;
      const next = {
        x: at.x,
        z: at.z,
        rotation_deg: normDeg(at.rotation_deg ?? p.rotation_deg),
      };
      const check = checkPlacement(state, p, next, { free: true });
      if (!check.ok) {
        onBlocked(check.reason || "It does not fit there.");
        return false;
      }
      commit(
        (s) => {
          const q = s.placements.find((x) => x.placement_id === id);
          Object.assign(q, {
            x: round3(next.x),
            z: round3(next.z),
            rotation_deg: next.rotation_deg,
            zone_id: zoneAfterMove(s, q, next),
          });
        },
        next.rotation_deg === p.rotation_deg ? "Move" : "Turn",
      );
      select(id);
      return true;
    },
    /** Would `moveTo(id, at)` be accepted? For live previews ({ok, reason}). */
    checkMove(id, at) {
      const p = placementById(id);
      return p
        ? checkPlacement(
            state,
            p,
            {
              x: at.x,
              z: at.z,
              rotation_deg: normDeg(at.rotation_deg ?? p.rotation_deg),
            },
            { free: true },
          )
        : { ok: false };
    },
    /** "model" | "loading" | "box" — whether a piece shows its real 3D model. */
    modelStatus: (id) => entries.get(id)?.status ?? null,
    /** Pieces that no longer fit where they stand, each with a reason. */
    conflicts: () => placementConflicts(state),
    /** Replace the zones (e.g. reset to the detected ones) as one undoable step. */
    setZones(zones, label = "Reset zones") {
      commit((s) => {
        s.zones = clone(zones);
      }, label);
    },
    selectZone: (id) => zoneEditor.select(id),
    fitsSelectedZone: (product) => {
      const z = zoneEditor.selected;
      return !z || (hasSize(product) && fitsZone(toMetres(product), z));
    },
    destroy() {
      el.removeEventListener("pointerdown", onPointerDown, true);
      el.removeEventListener("pointermove", onPointerMove, true);
      el.removeEventListener("pointerup", onPointerUp, true);
      el.removeEventListener("pointercancel", onPointerUp, true);
      window.removeEventListener("keydown", onKey);
      zoneEditor.destroy();
      for (const e of entries.values()) disposeEntry(e);
      entries.clear();
    },
  };
}

// ── Helpers ────────────────────────────────────────────────────────────────

/** Degrees in [0, 360), whole degrees (the API's rotation is an integer). */
function normDeg(deg) {
  return ((Math.round(Number(deg) || 0) % 360) + 360) % 360;
}

/** A catalog product (dimensions in cm) as a placement (metres) at `at`. */
export function asPlacement(product, at, zoneId) {
  const m = toMetres(product);
  return {
    product_id: product.id ?? product.product_id,
    name: product.name,
    category: product.category,
    subcategory: product.subcategory,
    price: Number(product.price) || 0,
    zone_id: zoneId,
    x: round3(at.x),
    z: round3(at.z),
    rotation_deg: at.rotation_deg ?? 0,
    width_m: m.width_m,
    depth_m: m.depth_m,
    height_m: m.height_m,
    model_url: product.model_url ?? null,
    image_url: product.image_url ?? null,
    dims_source: product.dims_source ?? null,
    // Suggested by auto-arrange, or added/swapped in by the shopper.
    origin: product.origin ?? "added",
  };
}

function toMetres(product) {
  if (product.width_m) return product;
  return {
    ...product,
    width_m: round3(product.width_cm / 100),
    depth_m: round3(product.depth_cm / 100),
    height_m: round3(product.height_cm / 100),
  };
}

function hasSize(p) {
  return (
    (p.width_m > 0 && p.depth_m > 0) ||
    (p.width_cm > 0 && p.depth_cm > 0 && p.height_cm > 0)
  );
}

/** Id of the zone a placement's centre stands in, or null. */
function zoneAt(state, at) {
  const z = state.zones.find(
    (zone) =>
      at.x >= zone.x &&
      at.x <= zone.x + zone.width_m &&
      at.z >= zone.z &&
      at.z <= zone.z + zone.depth_m,
  );
  return z ? z.id : null;
}

/** W × D × H: centimetres, or feet (one decimal) for a shopper working in feet. */
function sizeText(p, unit) {
  if (unit === "ft") {
    const ft = (m) => (m * FT_PER_M).toFixed(1);
    return `${ft(p.width_m)} × ${ft(p.depth_m)} × ${ft(p.height_m)} ft`;
  }
  const cm = (m) => Math.round(m * 100);
  return `${cm(p.width_m)} × ${cm(p.depth_m)} × ${cm(p.height_m)} cm`;
}

function area(p) {
  const [a, b] = footprintSize(p);
  return a * b;
}

function colourFor(subcategory = "") {
  let h = 0;
  for (const ch of subcategory) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

export function formatPrice(v) {
  return Math.round(Number(v) || 0).toLocaleString("en-PK");
}

function esc(s) {
  return String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}

const clone = (v) => JSON.parse(JSON.stringify(v));

// Re-exported for callers that only need the geometry.
export { footprint };
