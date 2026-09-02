/**
 * scannerPage.js — AI Room Scanner page logic
 * Works with the updated scanner.html structure.
 */

import { uploadImage } from "../api/uploadApi.js";
import { fetchCategories } from "../api/productsApi.js";
import { ApiError } from "../api/apiClient.js";
import { toast, toastError, toastSuccess } from "../components/toast.js";
import { productCard, initCartButtons } from "../components/productCard.js";

const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;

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

  if (!dropzone || !fileInput || !analyzeBtn) return;

  let selectedFile = null;

  // ── Load furniture categories into the dropdown (selection required) ─────
  if (categorySelect) {
    fetchCategories()
      .then((cats) => {
        categorySelect.innerHTML =
          `<option value="" disabled selected>Select a furniture category…</option>` +
          cats.map((c) => `<option value="${_esc(c)}">${_esc(c)}</option>`).join("");
      })
      .catch(() => {
        categorySelect.innerHTML = `<option value="" disabled selected>Could not load categories</option>`;
      });
  }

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
    analyzeBtn.disabled = false;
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
    const category = categorySelect?.value || "";
    if (!category) {
      toastError("Please select a furniture category first.");
      categorySelect?.focus();
      return;
    }
    if (!selectedFile) {
      toastError("Please select a room image first.");
      return;
    }

    document.getElementById("results-section")?.classList.add("hidden");
    _setLoading(true, analyzeBtn);

    try {
      const result = await uploadImage(selectedFile, category);
      _renderResults(result, preview.src, category);
      toastSuccess("Room analysis complete!");
    } catch (err) {
      document.getElementById("results-section")?.classList.add("hidden");
      toastError(
        err instanceof ApiError
          ? err.message
          : "Unexpected error — check console.",
      );
      console.error(err);
    } finally {
      _setLoading(false, analyzeBtn);
    }
  });
}

// ── Render results ─────────────────────────────────────────────────────────
function _renderResults(r, previewSrc, category) {
  const section = document.getElementById("results-section");
  section.classList.remove("hidden");

  // Show the user's own uploaded photo, unmodified — no AI overlay/annotations.
  document.getElementById("original-image").src = previewSrc;

  const titleEl = document.getElementById("recommendations-title");
  if (titleEl) {
    titleEl.textContent = category
      ? `Recommended ${category} For This Room`
      : "Recommended Furniture For This Room";
  }

  const scene = r.scene_analysis || { step1: {}, step2: {}, step3: {}, items: [], timings: {}, recommendations: [] };

  _renderRecommendations(scene.recommendations || []);

  section.scrollIntoView({ behavior: "smooth" });

  // Trigger scroll-in animations for result cards
  _initScrollAnimations(section);
}


// ── Recommended furniture (CLIP visual matching) ────────────────────────────
function _renderRecommendations(recommendations) {
  const section = document.getElementById("recommendations-section");
  const grid = document.getElementById("recommendations-grid");
  if (!section || !grid) return;

  if (!recommendations.length) {
    section.classList.add("hidden");
    return;
  }

  section.classList.remove("hidden");
  grid.innerHTML = recommendations
    .map((p, i) => productCard(p, { showBadge: true, depth: "pages", revealDelay: i * 60 }))
    .join("");
  initCartButtons(grid);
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
    "Remove people for better zone detection",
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
