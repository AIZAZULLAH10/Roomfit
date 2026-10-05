/**
 * scannerPage.js — AI Room Scanner page logic
 * Works with the updated scanner.html structure.
 */

import { uploadImage, refreshOcclusion } from "../api/uploadApi.js?v=2";
import { fetchCategories, fetchSubcategories, fetchColors } from "../api/productsApi.js";
import { ApiError } from "../api/apiClient.js";
import { toast, toastError, toastSuccess } from "../components/toast.js";
import { productCard, initCartButtons } from "../components/productCard.js";
import { bindModel3dStage, fitStageToImage, isPoseUsable } from "../components/model3dStage.js?v=8";
import { bindPlacementControls } from "../components/placementControls.js?v=1";
import { createFloorFrame } from "../utils/floorFrame.js?v=1";
import { cart } from "../components/cart.js";
import { feedbackBarHTML, setFeedbackContext, syncFeedbackBars } from "../components/feedbackBar.js?v=1";
import { API_BASE } from "../../../config.js";

const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;
const CART_ADD_HTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 01-8 0"/></svg> Add to Cart`;
const CART_ADDED_HTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg> Added`;

export function initScannerPage() {
  // Inject upload area and preview
  const uploadArea = document.getElementById("upload-area");
  const previewArea = document.getElementById("preview-area");
  const tipsArea = document.getElementById("scanner-tips");

  if (uploadArea) uploadArea.innerHTML = _uploadAreaHTML();
  if (previewArea) previewArea.innerHTML = _previewHTML();
  if (tipsArea) tipsArea.innerHTML = _tipsHTML();

  const dropzone = document.getElementById("drop-zone");
  const fileInput = document.getElementById("room-image");
  const preview = document.getElementById("preview-image");
  const placeholder = document.getElementById("preview-placeholder");
  const analyzeBtn = document.getElementById("analyze-btn");
  const rescanBtn = document.getElementById("rescan-btn");
  const categorySelect = document.getElementById("furniture-category");
  const typeSelect     = document.getElementById("furniture-type");
  const budgetSelect   = document.getElementById("budget-select");
  const filtersStatus  = document.getElementById("scan-filters-status");

  if (!dropzone || !fileInput || !analyzeBtn) return;

  let selectedFile = null;

  // ── Filters ─────────────────────────────────────────
  //
  // Room, furniture type and budget are all required. The analysis is shaped
  // by them — the recommender filters on type and price rather than scoring
  // them — so a scan without one would return pieces the shopper then has to
  // sift through by hand.

  /** Is everything needed to run a scan present? */
  function _readyToScan() {
    return Boolean(
      selectedFile && categorySelect?.value && typeSelect?.value && budgetSelect?.value,
    );
  }

  /** Enable the button only when it would work, and say what is missing. */
  function _refreshScanState() {
    const missing = [];
    if (!categorySelect?.value) missing.push("a room type");
    if (!typeSelect?.value) missing.push("a furniture type");
    if (!budgetSelect?.value) missing.push("a budget");
    if (!selectedFile) missing.push("a room photo");

    analyzeBtn.disabled = missing.length > 0;
    if (filtersStatus) {
      filtersStatus.textContent = missing.length
        ? `Still needed: ${missing.join(", ")}.`
        : "Ready to scan.";
      filtersStatus.classList.toggle("is-ready", missing.length === 0);
    }
  }

  if (categorySelect) {
    fetchCategories()
      .then((cats) => {
        categorySelect.innerHTML =
          `<option value="" disabled selected>Select a room…</option>` +
          cats.map((c) => `<option value="${_esc(c)}">${_esc(c)}</option>`).join("");
      })
      .catch(() => {
        categorySelect.innerHTML = `<option value="" disabled selected>Could not load rooms</option>`;
      })
      .finally(_refreshScanState);
  }

  /**
   * Furniture types depend on the room, so the list is fetched per room
   * rather than being a fixed set. Offering "Coffee Table" inside Bedroom
   * would be a choice that returns nothing.
   */
  async function _loadTypes(category) {
    if (!typeSelect) return;
    typeSelect.disabled = true;
    typeSelect.innerHTML = `<option value="">Loading…</option>`;
    try {
      const types = await fetchSubcategories(category);
      if (!types.length) {
        typeSelect.innerHTML = `<option value="">Nothing available in this room</option>`;
        return;
      }
      typeSelect.innerHTML =
        `<option value="" disabled selected>Select a furniture type…</option>` +
        types.map((t) =>
          `<option value="${_esc(t.value)}">${_esc(t.label)} (${t.count})</option>`).join("");
      typeSelect.disabled = false;
    } catch {
      typeSelect.innerHTML = `<option value="">Could not load types</option>`;
    } finally {
      _refreshScanState();
    }
  }

  // ── Colour ──────────────────────────────────────────
  //
  // Optional, and built from colours the chosen furniture type actually
  // comes in. A fixed palette would offer blue over a catalogue with no
  // blue furniture, so every swatch here returns something.
  const colorsWrap = document.getElementById("scan-colors");
  const colorsRow  = document.getElementById("scan-colors-row");
  let selectedColor = "";

  async function _loadColors(category, subcategory) {
    selectedColor = "";
    if (!colorsWrap || !colorsRow) return;
    if (!category || !subcategory) {
      colorsWrap.hidden = true;
      colorsRow.innerHTML = "";
      return;
    }
    const colors = await fetchColors(category, subcategory);
    // One colour is not a choice — showing a single swatch that changes
    // nothing would just be another thing to click.
    if (colors.length < 2) {
      colorsWrap.hidden = true;
      colorsRow.innerHTML = "";
      return;
    }
    colorsRow.innerHTML =
      `<button type="button" class="scan-color is-active" data-color=""
               role="radio" aria-checked="true">Any colour</button>` +
      colors.map((c) => `
        <button type="button" class="scan-color" data-color="${_esc(c.value)}"
                role="radio" aria-checked="false"
                title="${_esc(c.label)} — ${c.count} available">
          <span class="scan-color__chip" style="background:${_esc(c.hex)}"></span>
          ${_esc(c.label)} <span class="scan-color__count">${c.count}</span>
        </button>`).join("");
    colorsWrap.hidden = false;

    colorsRow.querySelectorAll(".scan-color").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedColor = btn.dataset.color || "";
        colorsRow.querySelectorAll(".scan-color").forEach((b) => {
          const on = b === btn;
          b.classList.toggle("is-active", on);
          b.setAttribute("aria-checked", String(on));
        });
      });
    });
  }

  categorySelect?.addEventListener("change", () => {
    _loadTypes(categorySelect.value);
    _loadColors(categorySelect.value, "");
    _refreshScanState();
  });
  typeSelect?.addEventListener("change", () => {
    _loadColors(categorySelect?.value, typeSelect.value);
    _refreshScanState();
  });
  budgetSelect?.addEventListener("change", _refreshScanState);

  // ── File selection ─────────────────────────────────
  fileInput.addEventListener("change", (e) => _selectFile(e.target.files[0]));
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dropzone--over");
  });
  dropzone.addEventListener("dragleave", () =>
    dropzone.classList.remove("dropzone--over"),
  );
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dropzone--over");
    _selectFile(e.dataTransfer.files[0]);
  });

  function _selectFile(file) {
    if (!file) return;
    if (!ALLOWED_TYPES.includes(file.type)) {
      toastError("Only JPEG, PNG or WEBP images allowed.");
      return;
    }
    if (file.size > MAX_BYTES) {
      toastError("Image must be smaller than 10 MB.");
      return;
    }
    selectedFile = file;
    _refreshScanState();
    const reader = new FileReader();
    reader.onload = (ev) => {
      preview.src = ev.target.result;
      preview.classList.remove("hidden");
      placeholder?.classList.add("hidden");
    };
    reader.readAsDataURL(file);
    _showMsg(
      "Image ready — click <strong>Analyze Room</strong> to start.",
      "success",
    );
  }

  // ── Rescan ──────────────────────────────────────────
  rescanBtn?.addEventListener("click", () => {
    document.getElementById("results-section")?.classList.add("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  // ── Analyze ─────────────────────────────────────────
  analyzeBtn.addEventListener("click", async () => {
    if (!_readyToScan()) {
      // The button is disabled in this state, so this only runs if something
      // re-enabled it; the message still has to say what is wrong.
      toastError("Choose a room, a furniture type and a budget first.");
      (!categorySelect?.value ? categorySelect
        : !typeSelect?.value ? typeSelect
        : budgetSelect)?.focus();
      return;
    }
    const category = categorySelect.value;
    const subcategory = typeSelect.value;
    const maxPrice = Number(budgetSelect.value);

    document.getElementById("results-section")?.classList.add("hidden");
    _showMsg("Analysing your room photo — this can take about 30 seconds…", "success");
    _setLoading(true, analyzeBtn);

    try {
      const color = selectedColor;
      const result = await uploadImage(selectedFile, category, { subcategory, maxPrice, color });
      _renderResults(result, preview.src, category, { subcategory, color, maxPrice });
      const found = (result.scene_analysis?.recommendations || []).length;
      if (found) {
        toastSuccess("Room analysis complete!");
      } else {
        // The analysis itself succeeded; it is the shopper's constraints that
        // matched nothing, and saying so is more use than "complete".
        toastError(_emptyReason(
          { subcategory, color, maxPrice }, result.scene_analysis?.recommendation_filter || {},
        ));
      }
    } catch (err) {
      document.getElementById("results-section")?.classList.add("hidden");
      const msg =
        err instanceof ApiError
          ? err.message
          : "Unexpected error — check console.";
      _showMsg(msg, "error");
      toastError(msg);
      console.error(err);
    } finally {
      _setLoading(false, analyzeBtn);
    }
  });
}

/**
 * Why a scan returned nothing, in the shopper's own terms.
 *
 * Colour is named first when one was picked, because the colour swatches
 * only ever offer colours that exist in that furniture type — so a colour
 * that comes back empty means it was the budget that ruled the rest out,
 * and saying both is what makes the result actionable.
 */
/**
 * The real reason a scan came back empty, for the toast and the results panel.
 * Budget advice is only right when nothing was removed for the room itself:
 * telling someone with "Any budget" to raise it is wrong when every piece was
 * too big for the floor or clashed with the light.
 */
function _emptyReason(filters, f = {}) {
  const clashed = (f.removed_lighting || 0) + (f.removed_colour || 0);
  // Stock and size are checked before the colour clash. The colour gate removes
  // a few pieces in almost every room, so testing it first made it the stated
  // reason even when the page was really emptied by stock or by the floor —
  // sending the shopper to change a colour that was never the problem.
  if (f.out_of_stock) {
    const type = (filters.subcategory || "furniture").replace(/_/g, " ");
    return `${type.replace(/^./, (c) => c.toUpperCase())} matching your choices ${f.out_of_stock === 1 ? "is" : "are"} out of stock right now.`;
  }
  if (f.removed_size) {
    const type = (filters.subcategory || "furniture").replace(/_/g, " ");
    return `No ${type} fits the empty floor in this photo.`;
  }
  if (clashed) return "Nothing in stock suits this room's colours and lighting.";
  return _noMatchMessage(filters);
}

function _noMatchMessage({ subcategory, color, maxPrice }) {
  const type = (subcategory || "furniture").replace(/_/g, " ");
  const budget = maxPrice && maxPrice < 99999999
    ? ` under Rs. ${Number(maxPrice).toLocaleString("en-PK")}`
    : "";
  if (color) {
    return `No ${color.toLowerCase()} ${type} available${budget}. ` +
           `Try another colour or raise the budget.`;
  }
  return `No ${type} available${budget}. Try raising the budget.`;
}

// ── Render results ─────────────────────────────────────────────────────────
function _renderResults(r, previewSrc, category, filters = {}) {
  setFeedbackContext(r.upload_id);
  const section = document.getElementById("results-section");
  section.classList.remove("hidden");

  const originalImg = document.getElementById("original-image");
  if (originalImg) originalImg.src = previewSrc;

  const titleEl = document.getElementById("recommendations-title");
  if (titleEl) {
    titleEl.textContent = category
      ? `Recommended ${category} For This Room`
      : "Recommended Furniture For This Room";
  }

  const subtitle = document.getElementById("results-subtitle");
  if (subtitle) {
    subtitle.textContent = "Catalog products placed on your uploaded photo.";
  }

  const scene = r.scene_analysis || { step1: {}, step2: {}, step3: {}, items: [], timings: {}, recommendations: [] };

  _renderRoomReadout(scene);
  _renderStagedPreviews(
    scene.recommendations || [], r.original_image_url, previewSrc, scene.camera_pose,
    { placement: scene.placement, uploadId: r.upload_id },
  );
  _bindFloorDebugToggle(scene.floor_debug_url);
  _applyOcclusionLayer(scene.occlusion_url);
  _renderRecommendations(scene.recommendations || [], filters, scene.recommendation_filter || {});

  section.scrollIntoView({ behavior: "smooth" });

  // Trigger scroll-in animations for result cards
  _initScrollAnimations(section);
}


// ── Furniture composited into a copy of the room photo ────────────────────
const IMG_PLACEHOLDER = "data:image/svg+xml," + encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="240" height="180" viewBox="0 0 24 24" fill="#f4f4f4" stroke="#c4b8ae" stroke-width="1.15">
    <rect x="3" y="3" width="18" height="18" rx="2" fill="#f4f4f4"/>
    <circle cx="8.5" cy="8.5" r="1.5"/>
    <polyline points="21 15 16 10 5 21"/>
  </svg>`
);

function _processedUrl(path) {
  if (!path) return "";
  if (path.startsWith("http") || path.startsWith("data:") || path.startsWith("blob:")) return path;
  return `${API_BASE}${path}`;
}

function _catalogUrl(p) {
  const rel = String(p?.image_url || "").replace(/^\.\//, "");
  if (!rel) return "";
  if (/^https?:/i.test(rel) || rel.startsWith("data:")) return rel;
  if (rel.startsWith("/")) return _processedUrl(rel);
  return `../${rel}`;
}

function _setImg(img, urls) {
  if (!img) return;
  const queue = [...new Set((urls || []).filter(Boolean))];
  const next = () => {
    const url = queue.shift();
    if (!url) {
      img.onerror = null;
      img.src = IMG_PLACEHOLDER;
      return;
    }
    img.onerror = next;
    img.src = url;
  };
  next();
}

function _renderStagedPreviews(recommendations, originalRoomUrl, previewSrc, cameraPose, placementCtx = {}) {
  const section = document.getElementById("staged-section");
  const hero = document.getElementById("staged-hero");
  const roomImg = document.getElementById("staged-room-img");
  const heroTitle = document.getElementById("staged-hero-title");
  const heroDims = document.getElementById("staged-hero-dims");
  const heroPrice = document.getElementById("staged-hero-price");
  const thumbs = document.getElementById("staged-thumbs");
  const caption = document.getElementById("staged-caption");
  if (!section || !hero || !roomImg || !thumbs) return;

  const staged = (recommendations || []).filter((p) => p.image_url);
  if (!staged.length) {
    section.classList.add("hidden");
    hero.classList.add("hidden");
    thumbs.innerHTML = "";
    return;
  }

  section.classList.remove("hidden");
  hero.classList.remove("hidden");

  const model3d = _rebuildModel3dStage(cameraPose, placementCtx);
  const roomFallbacks = [previewSrc, _processedUrl(originalRoomUrl)];
  if (caption) {
    caption.textContent = model3d
      ? (cameraPose?.source === "marker"
          ? "Marker detected — placed in 3D at measured scale. Use the buttons to rotate."
          : "Placed in 3D on your floor (estimated scale). Use the buttons to rotate.")
      : "Showing catalog images — no floor area could be measured in this photo.";
  }

  const show = (p) => {
    _stagedProduct = p;
    const showToken = ++_showToken;
    if (heroTitle) heroTitle.textContent = p.name;
    if (heroDims) {
      heroDims.textContent = (p.width_cm && p.depth_cm)
        ? `${p.width_cm} × ${p.depth_cm} cm`
        : "";
    }
    if (heroPrice) {
      heroPrice.textContent = p.price != null
        ? `Rs. ${Number(p.price).toLocaleString("en-PK")}`
        : "";
    }
    _syncStagedCartButton(p);
    const fbSlot = document.getElementById("staged-feedback");
    if (fbSlot) { fbSlot.innerHTML = feedbackBarHTML(p.id); syncFeedbackBars(fbSlot); }
    thumbs.querySelectorAll(".staged-thumb").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.id === String(p.id));
    });

    // The room photo is the backdrop; the mesh is rendered over it in 3D.
    const fit = () => fitStageToImage(document.getElementById("staged-stage"), roomImg);
    roomImg.onload = fit;
    roomImg.alt = "Your room";
    roomImg.dataset.roomSrc = roomFallbacks.find(Boolean) || '';
    _setImg(roomImg, roomFallbacks);
    if (roomImg.complete && roomImg.naturalWidth) fit();

    _showFit(p);

    _setPlacementAvailable(false);
    _showSizeNote(1);
    if (!model3d || !p.model_url) {
      // No pose, or no mesh for this product — show the catalog image alone
      // rather than compositing something that cannot be placed correctly.
      model3d?.hide();
      return;
    }
    // An oversized piece is still stood in the room and the fit label says
    // in words that it will not fit. With an estimated scale the stage may
    // resize the picture to a comfortable size (model3dStage.js); the note
    // over the render says so, and the dimensions and label stay real.
    model3d.load(p).then((ok) => {
      // A later click may have replaced this piece while its mesh loaded.
      if (showToken !== _showToken) return;
      if (!ok) {
        model3d.hide();
        return;
      }
      // Each piece starts where the backend placed it, unturned.
      _placementCtl?.setProduct(p);
      _setPlacementAvailable(Boolean(_placementCtl));
    });
  };

  thumbs.innerHTML = staged.map((p, i) => `
    <button type="button" class="staged-thumb${i === 0 ? " is-active" : ""}" data-id="${p.id}" aria-label="${_esc(p.name)}">
      <img alt="${_esc(p.name)}" />
    </button>`).join("");

  thumbs.querySelectorAll(".staged-thumb").forEach((btn, i) => {
    const p = staged[i];
    _setImg(btn.querySelector("img"), [_catalogUrl(p)]);
    btn.addEventListener("click", () => show(p));
  });
  show(staged[0]);
  _bindToolbarButtons();
  _bindStagedCartButton();
  _bindStageResize();
}

/**
 * How a piece measures up against the free floor, in the shopper's terms.
 * Null when the backend could not measure the floor.
 */
function _fitLabel(p) {
  const status = p?.fit_status;
  if (!status) return null;
  const need = (p.width_cm && p.depth_cm)
    ? `${Math.round(p.width_cm)} × ${Math.round(p.depth_cm)} cm`
    : "";
  const [fw, fd] = p.free_space_cm || [];
  const free = fw && fd ? `${Math.round(fw)} × ${Math.round(fd)} cm` : "";
  const detail = need && free ? `Needs ${need}; largest free floor ≈ ${free}.` : "";
  if (status === "too_large") {
    return { kind: "too-large", short: "Too large for this space", detail };
  }
  if (status === "tight") {
    return { kind: "tight", short: "Tight fit — measure first", detail: `${detail} Scale is estimated.` };
  }
  return { kind: "fits", short: "Fits this space", detail: "" };
}

/** Flag a preview drawn at other than real size (scale 1 = real). */
function _showSizeNote(scale) {
  const note = document.getElementById("staged-size-note");
  if (note) note.hidden = Math.abs(scale - 1) < 0.01;
}

function _showFit(p) {
  const chip = document.getElementById("staged-fit-chip");
  const note = document.getElementById("staged-hero-fit");
  const fit = _fitLabel(p);
  // Only a misfit earns a label over the render; a piece that fits needs no
  // warning drawn across the room.
  const warn = fit && fit.kind !== "fits";
  if (chip) {
    chip.hidden = !warn;
    chip.textContent = warn ? fit.short : "";
    chip.dataset.kind = warn ? fit.kind : "";
  }
  if (note) {
    note.hidden = !fit;
    note.textContent = fit ? [fit.short, fit.detail].filter(Boolean).join(" — ") : "";
    note.dataset.kind = fit ? fit.kind : "";
  }
}

/**
 * The fit line once the shopper has moved or turned the piece.
 *
 * The backend's label describes the spot it chose. After a move, the piece is
 * wherever the shopper left it — and the controls only let it rest where its
 * whole footprint is on free floor, so there it fits. An oversized piece that
 * has only been turned keeps the backend's label until a turn makes it fit.
 */
function _showPlacementFit({ fitsHere, changed }) {
  if (!_stagedProduct) return;
  _showFit(changed && fitsHere ? { ..._stagedProduct, fit_status: "fits" } : _stagedProduct);
}

let _model3dCtl = null;
let _placementCtl = null;
let _floorDebugUrl = null;
/** The piece on the 3D stage, and a counter so a slow mesh load cannot
 *  overwrite a piece the shopper has since switched to. */
let _stagedProduct = null;
let _showToken = 0;

/**
 * Diagnostic view: the 1m grid the backend drew on the solved floor.
 * Without a marker the camera pose rests on assumptions, and a wrong floor
 * plane looks much like a right one in the final render — this shows it.
 */
function _bindFloorDebugToggle(url) {
  const btn = document.getElementById('staged-floor-debug');
  const roomImg = document.getElementById('staged-room-img');
  if (!btn || !roomImg) return;
  _floorDebugUrl = url || null;
  btn.hidden = !_floorDebugUrl;
  if (!_floorDebugUrl) return;
  if (btn.dataset.bound) return;
  btn.dataset.bound = '1';
  btn.addEventListener('click', () => {
    const showing = btn.dataset.showing === '1';
    const viewer = document.querySelector('.staged-model3d');
    const occl = document.getElementById('staged-occlusion');
    if (showing) {
      btn.dataset.showing = '0';
      btn.textContent = 'Show floor grid';
      if (viewer) viewer.hidden = false;
      if (occl && occl.dataset.available === '1') occl.hidden = false;
      _setImg(roomImg, [roomImg.dataset.roomSrc].filter(Boolean));
    } else {
      btn.dataset.showing = '1';
      btn.textContent = 'Hide floor grid';
      // The model would sit on top of the grid it is meant to be checked
      // against, so it is hidden while the diagnostic is up — and a drag
      // mode would act on a piece nobody can see.
      _placementCtl?.setMode('off');
      if (viewer) viewer.hidden = true;
      if (occl) occl.hidden = true;
      _setImg(roomImg, [_processedUrl(_floorDebugUrl)]);
    }
  });
}
/**
 * Reinstate the parts of the photo that stand in front of the furniture.
 *
 * The 3D viewer composites over the room photo, so without this the model is
 * drawn on top of everything — including furniture nearer the camera than the
 * spot it is standing on. The backend cuts those pixels out of the photo by
 * depth; putting them back above the viewer restores the ordering.
 *
 * Null url means depth was unavailable, and the model renders in front as it
 * did before — wrong, but no worse than it was.
 */
function _applyOcclusionLayer(url) {
  const layer = document.getElementById('staged-occlusion');
  if (!layer) return;
  if (!url) {
    layer.hidden = true;
    layer.removeAttribute('src');
    layer.dataset.available = '0';
    return;
  }
  layer.dataset.available = '1';
  layer.src = _processedUrl(url);
  layer.hidden = false;
}

/** Show or hide the occlusion layer without forgetting whether one exists. */
function _setOcclusionVisible(visible) {
  const layer = document.getElementById('staged-occlusion');
  if (layer) layer.hidden = !visible || layer.dataset.available !== '1';
}

let _stageResizeBound = false;

/** The pose is per-photo, so the 3D stage is rebuilt on every analysis. */
function _rebuildModel3dStage(cameraPose, { placement, uploadId } = {}) {
  _placementCtl?.destroy();
  _placementCtl = null;
  _model3dCtl?.destroy();
  _model3dCtl = null;
  _setPlacementAvailable(false);
  if (!isPoseUsable(cameraPose)) return null;

  const stageEl = document.getElementById("staged-stage");
  try {
    _model3dCtl = bindModel3dStage({ stageEl, pose: cameraPose, onDisplayScale: _showSizeNote });
  } catch (err) {
    console.error("3D stage init failed", err);
    _model3dCtl = null;
  }
  if (_model3dCtl) {
    _placementCtl = _bindPlacement(stageEl, _model3dCtl, cameraPose, placement, uploadId);
  }
  return _model3dCtl;
}

const MODE_HINTS = {
  rotate: "Drag left or right across the photo to turn the piece.",
  move: "Drag the piece across the floor — it stays clear of everything in the room.",
};

/**
 * Rotate / Move toggles for this scan. Null when the scan returned no floor
 * geometry (no free floor was measured), in which case the toggles stay
 * hidden and the preview keeps only the step buttons.
 */
function _bindPlacement(stageEl, stage, cameraPose, placement, uploadId) {
  const frame = createFloorFrame(placement);
  if (!frame) return null;

  const hint = document.getElementById("staged-mode-hint");
  // Only the newest recut may land: an older one finishing late would put the
  // occlusion for a spot the piece has already left.
  let occlusionRequest = 0;

  return bindPlacementControls({
    stageEl,
    stage,
    frame,
    homePct: cameraPose.target_pixel_pct || [0.5, 0.5],
    buttons: {
      rotate: document.getElementById("staged-mode-rotate"),
      move: document.getElementById("staged-mode-move"),
    },
    onModeChange: (mode) => {
      if (!hint) return;
      hint.textContent = MODE_HINTS[mode] || "";
      hint.hidden = !MODE_HINTS[mode];
    },
    onChange: _showPlacementFit,
    // The cut-out belongs to the spot the piece is leaving.
    onMoveStart: () => _setOcclusionVisible(false),
    onMoved: async (pixel) => {
      const request = ++occlusionRequest;
      if (!pixel) {
        _setOcclusionVisible(true);
        return;
      }
      let url = null;
      try {
        ({ occlusion_url: url } = await refreshOcclusion(uploadId, pixel.px, pixel.py));
      } catch (err) {
        // No cut-out is the safe failure: the piece is simply drawn in front.
        console.warn("Occlusion refresh failed", err);
      }
      if (request === occlusionRequest) _applyOcclusionLayer(url);
    },
    onBlocked: (message) => toast(message, "info", 2500),
  });
}

/** The Rotate / Move toggles only make sense while a movable piece is shown. */
function _setPlacementAvailable(available) {
  for (const id of ["staged-mode-rotate", "staged-mode-move"]) {
    const btn = document.getElementById(id);
    if (btn) btn.hidden = !available;
  }
  if (!available) _placementCtl?.setMode("off");
}

/** The stage currently showing the product, if any. */
function _activeStage() {
  const viewer = document.querySelector(".staged-model3d");
  return _model3dCtl && viewer && !viewer.hidden ? _model3dCtl : null;
}

function _bindStageResize() {
  if (_stageResizeBound) return;
  _stageResizeBound = true;
  window.addEventListener("resize", () => {
    const roomImg = document.getElementById("staged-room-img");
    const stageEl = document.getElementById("staged-stage");
    fitStageToImage(stageEl, roomImg);
    _model3dCtl?.relayout?.();
  });
}

function _bindToolbarButtons() {
  // Resolved per click, not captured: the stage and its placement controls
  // are rebuilt for every scan. With placement controls, turns are checked
  // against the free floor; without them, the stage simply turns.
  const actions = [
    ["staged-rot-left", (s, p) => (p ? p.rotateBy(-30) : s.rotate(-30))],
    ["staged-rot-right", (s, p) => (p ? p.rotateBy(30) : s.rotate(30))],
    ["staged-reset", (s, p) => (p ? p.reset() : s.reset())],
  ];
  for (const [id, run] of actions) {
    const btn = document.getElementById(id);
    if (!btn || btn.dataset.bound) continue;
    btn.dataset.bound = "1";
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const stage = _activeStage();
      if (stage) run(stage, _placementCtl);
    });
  }
}

function _cartProduct(p) {
  return {
    id: p.id,
    name: p.name,
    category: p.category,
    subcategory: p.subcategory,
    price: p.price,
    image_url: _catalogUrl(p),
    width_cm: p.width_cm,
    depth_cm: p.depth_cm,
    height_cm: p.height_cm,
  };
}

function _syncStagedCartButton(p) {
  const btn = document.getElementById("staged-add-cart");
  if (!btn || !p) return;
  const inCart = cart.has(p.id);
  btn.dataset.id = String(p.id);
  btn.dataset.product = encodeURIComponent(JSON.stringify(_cartProduct(p)));
  btn.classList.toggle("in-cart", inCart);
  btn.innerHTML = inCart ? CART_ADDED_HTML : CART_ADD_HTML;
}

function _bindStagedCartButton() {
  const btn = document.getElementById("staged-add-cart");
  if (!btn || btn.dataset.bound) return;
  btn.dataset.bound = "1";
  btn.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    const raw = btn.dataset.product;
    if (!raw) return;
    try {
      const product = JSON.parse(decodeURIComponent(raw));
      if (cart.has(product.id)) return;
      cart.add(product);
      btn.classList.add("in-cart");
      btn.innerHTML = CART_ADDED_HTML;
      toastSuccess(`${product.name ?? "Product"} added to cart!`);
    } catch (err) {
      console.error("Cart error", err);
    }
  });
}

// ── What the scan measured ─────────────────────────────────────────────────
/**
 * Floor, free space, light and palette, in one strip above the results.
 *
 * The area figures come from the solved floor plane, so they are only as
 * exact as the scale. With an ArUco marker that scale is measured; without
 * one it rests on an assumed camera height, and the readout says so instead
 * of showing a bare number that looks surveyed.
 */
function _renderRoomReadout(scene) {
  const el = document.getElementById("room-readout");
  if (!el) return;
  const fs = scene.free_space;
  const rs = scene.room_style;
  if (!fs && !rs) { el.classList.add("hidden"); return; }

  const m2 = (v) => `${Number(v).toFixed(1)} m²`;
  const tiles = [];

  if (fs) {
    if (fs.floor_area_m2 > 0) {
      tiles.push(["Floor visible", m2(fs.floor_area_m2), "at least, floor under furniture is hidden"]);
      tiles.push(["Free", m2(fs.total_area_m2), `${Math.round(fs.free_pct)}% of the floor`]);
      tiles.push(["Occupied", m2(fs.occupied_area_m2), "furniture and walkways"]);
    } else {
      tiles.push(["Free floor", m2(fs.total_area_m2), "open floor you can place on"]);
    }
    tiles.push([
      "Largest piece that fits",
      `${(fs.max_width_m * 100).toFixed(0)} × ${(fs.max_depth_m * 100).toFixed(0)} cm`,
      "biggest clear rectangle",
    ]);
  }

  if (rs) {
    const lum = rs.luminance;
    const light = lum < 0.40 ? "Dim" : lum > 0.68 ? "Bright" : "Balanced";
    const tone = rs.warmth > 0.08 ? "warm" : rs.warmth < -0.08 ? "cool" : "neutral";
    tiles.push(["Room light", `${light}, ${tone}`, `${Math.round(lum * 100)}% brightness`]);
  }

  const swatches = (rs?.palette || [])
    .map((c) => `<span class="room-readout__swatch" style="background:rgb(${c.join(",")})" title="rgb(${c.join(", ")})"></span>`)
    .join("");

  const scale = fs
    ? (fs.scale_source === "marker"
        ? "Measured from your ArUco marker."
        : "Estimated without a marker: place one in the photo for exact measurements.")
    : "";

  el.innerHTML = `
    <div class="room-readout__grid">
      ${tiles.map(([label, value, note]) => `
        <div class="room-readout__tile">
          <span class="room-readout__label">${_esc(label)}</span>
          <strong class="room-readout__value">${_esc(value)}</strong>
          <span class="room-readout__note">${_esc(note)}</span>
        </div>`).join("")}
      ${swatches ? `
        <div class="room-readout__tile">
          <span class="room-readout__label">Room colours</span>
          <span class="room-readout__swatches">${swatches}</span>
          <span class="room-readout__note">furniture is matched to these</span>
        </div>` : ""}
    </div>
    ${scale ? `<p class="room-readout__scale">${_esc(scale)}</p>` : ""}`;
  el.classList.remove("hidden");
}

// ── Recommended furniture (CLIP visual matching) ────────────────────────────
function _renderRecommendations(recommendations, filters = {}, styleFilter = {}) {
  const section = document.getElementById("recommendations-section");
  const grid = document.getElementById("recommendations-grid");
  if (!section || !grid) return;

  if (!recommendations.length) {
    // Shown rather than hidden: the shopper asked for something specific and
    // an empty page leaves them wondering whether the scan failed. Naming
    // the constraint that ruled everything out is the answer to that.
    //
    // Two different reasons look identical from here. If pieces were removed
    // for clashing with the room, the catalogue has stock and the room is
    // what ruled it out, which is a different message from "nothing exists".
    const clashed = (styleFilter.removed_lighting || 0) + (styleFilter.removed_colour || 0);
    const tooBig = styleFilter.removed_size || 0;
    const noStock = styleFilter.out_of_stock || 0;
    if (!clashed && !tooBig && noStock) {
      section.classList.remove("hidden");
      grid.innerHTML = `
        <div class="recs-empty">
          <p class="recs-empty__title">${_esc(_emptyReason(filters, styleFilter))}</p>
          <p class="recs-empty__hint">Your room was analysed successfully. These pieces exist in the catalogue but have no units available, so they cannot be recommended. Try another furniture type or check back soon.</p>
        </div>`;
      return;
    }
    if (!clashed && tooBig) {
      section.classList.remove("hidden");
      grid.innerHTML = `
        <div class="recs-empty">
          <p class="recs-empty__title">Nothing in stock fits the empty floor in this photo.</p>
          <p class="recs-empty__hint">${tooBig} piece${tooBig === 1 ? " was" : "s were"} too large for the free space, which would have covered furniture already in the room. Try another furniture type or a photo showing more open floor.</p>
        </div>`;
      return;
    }
    const title = clashed
      ? "Nothing in stock suits this room's colours and lighting."
      : _noMatchMessage(filters);
    const hint = clashed
      ? `${clashed} piece${clashed === 1 ? " was" : "s were"} left out because ${
          styleFilter.removed_lighting ? "dark furniture would disappear in this light" : "their colours clash with the room"
        }. Try a brighter photo, or pick a specific colour.`
      : "Your room was analysed successfully — only the catalogue came up short.";
    section.classList.remove("hidden");
    grid.innerHTML = `
      <div class="recs-empty">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true">
          <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
        </svg>
        <p class="recs-empty__title">${_esc(title)}</p>
        <p class="recs-empty__hint">${_esc(hint)}</p>
      </div>`;
    return;
  }

  section.classList.remove("hidden");
  grid.innerHTML = recommendations
    .map((p, i) => productCard(p, { showBadge: true, depth: "pages", reveal: false, revealDelay: i * 60 }))
    .join("");
  initCartButtons(grid);
  const byId = new Map(recommendations.map((p) => [String(p.id), p]));
  grid.querySelectorAll(".product-card[data-id]").forEach((card) => {
    const fit = _fitLabel(byId.get(card.dataset.id));
    if (fit && fit.kind !== "fits") {
      card.querySelector(".product-card__img-wrap")?.insertAdjacentHTML(
        "beforeend",
        `<span class="product-card__fit" data-kind="${fit.kind}" title="${_esc(fit.detail)}">${_esc(fit.short)}</span>`,
      );
    }
    card.insertAdjacentHTML("beforeend", feedbackBarHTML(card.dataset.id));
  });
  syncFeedbackBars(grid);
}

// ── Scroll animations for result cards ─────────────────────────────────────
function _initScrollAnimations(root) {
  const cards = root.querySelectorAll(
    ".result-card, .result-images-grid > div",
  );
  cards.forEach((card, i) => {
    card.style.opacity = "0";
    card.style.transform = "translateY(24px)";
    card.style.transition = `opacity 0.5s ease ${i * 0.1}s, transform 0.5s ease ${i * 0.1}s`;
  });
  const obs = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.style.opacity = "1";
          e.target.style.transform = "translateY(0)";
          obs.unobserve(e.target);
        }
      });
    },
    { threshold: 0.08 },
  );
  cards.forEach((card) => obs.observe(card));
}

// ── Upload area HTML ───────────────────────────────────────────────────────
function _uploadAreaHTML() {
  return `
    <div id="drop-zone" class="dropzone">
      <input id="room-image" type="file" accept="image/jpeg,image/png,image/webp" hidden />
      <div class="dropzone__prompt">
        <svg class="dropzone__icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <polyline points="16 16 12 12 8 16"/>
          <line x1="12" y1="12" x2="12" y2="21"/>
          <path d="M20.39 18.39A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.3"/>
        </svg>
        <p class="dropzone__label"><strong>Click to browse</strong> or drag &amp; drop</p>
        <p class="dropzone__hint">JPEG · PNG · WEBP &nbsp;|&nbsp; Max 10 MB</p>
      </div>
    </div>`;
}

function _previewHTML() {
  return `
    <div class="preview-card">
      <img id="preview-image" class="preview-image hidden" alt="Preview" />
      <div id="preview-placeholder" class="preview-placeholder">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" width="56" height="56">
          <rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>
        </svg>
        <h3>No image selected</h3>
        <p>Upload a room photo to preview it here</p>
      </div>
    </div>`;
}

function _tipsHTML() {
  const tips = [
    "Capture the full room in frame",
    "Use bright, even lighting",
    "Keep the camera steady",
    "Use high-resolution photos",
    "Remove people for a clearer floor area",
  ];
  return `
    <div class="tips-card">
      <h3>Scan Tips</h3>
      <ul>${tips.map((t) => `<li>✓ ${t}</li>`).join("")}</ul>
    </div>`;
}

// ── Helpers ────────────────────────────────────────────────────────────────
function _showMsg(html, type = "error") {
  const slot = document.getElementById("msg-slot");
  if (!slot) return;
  slot.innerHTML = `<div class="validation-message ${type}">${html}</div>`;
}

function _setLoading(on, btn) {
  btn.disabled = on;
  btn.innerHTML = on
    ? `<span class="btn__spinner"></span> Analysing…`
    : `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg> Analyze Room`;
}

function _esc(s) {
  const d = document.createElement("div");
  d.textContent = String(s ?? "");
  return d.innerHTML;
}
