/**
 * scannerPage.js — AI Room Scanner page logic
 * Works with the updated scanner.html structure.
 */

import { uploadImage } from "../api/uploadApi.js";
import { ApiError } from "../api/apiClient.js";
import { toast, toastError, toastSuccess } from "../components/toast.js";

const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;
const API_BASE = "http://127.0.0.1:8000";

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

  if (!dropzone || !fileInput || !analyzeBtn) return;

  let selectedFile = null;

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
    if (!selectedFile) {
      toastError("Please select a room image first.");
      return;
    }

    document.getElementById("results-section")?.classList.add("hidden");
    _setLoading(true, analyzeBtn);

    try {
      const result = await uploadImage(selectedFile);
      _renderResults(result, preview.src);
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
function _renderResults(r, previewSrc) {
  const section = document.getElementById("results-section");
  section.classList.remove("hidden");

  // Images — side by side
  document.getElementById("original-image").src = previewSrc;
  const procEl = document.getElementById("processed-image");
  if (r.processed_image_url) {
    procEl.src = `${API_BASE}${r.processed_image_url}`;
  } else {
    procEl.src = previewSrc;
  }

  // Detected objects
  _renderObjects(r.objects);

  // Placeable spaces list
  _renderPlaceableList("space-list", r.regions);

  // Doors list
  _renderDoorList("door-list", r.regions);

  section.scrollIntoView({ behavior: "smooth" });

  // Trigger scroll-in animations for result cards
  _initScrollAnimations(section);
}

function _renderObjects(objects) {
  const body = document.getElementById("objects-body");
  if (!body) return;
  if (!objects || objects.object_count === 0) {
    body.innerHTML = `<p class="muted">No objects detected in the scene.</p>`;
    return;
  }
  body.innerHTML = `
    <div class="obj-tags">
      ${objects.objects
        .map(
          (o) => `
        <div class="obj-tag">
          <span class="obj-tag__dot"></span>
          <span class="obj-tag__label">${_esc(o.label)}</span>
          <span class="obj-tag__conf">${Math.round(o.confidence * 100)}%</span>
        </div>`,
        )
        .join("")}
    </div>`;
}

function _renderPlaceableList(id, reg) {
  const ul = document.getElementById(id);
  if (!ul) return;
  const count = reg?.placeable_space_count || 0;
  if (count === 0) {
    ul.innerHTML = `<li class="list-empty muted">No open placeable zones detected in this image.</li>`;
    return;
  }
  const items = Array.from(
    { length: count },
    (_, i) => `Placeable zone ${i + 1} — open floor area detected`,
  );
  ul.innerHTML = items
    .map(
      (t) => `
    <li class="list-item">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" width="14" height="14"><polyline points="20 6 9 17 4 12"/></svg>
      <span>${_esc(t)}</span>
    </li>`,
    )
    .join("");
}

function _renderDoorList(id, reg) {
  const ul = document.getElementById(id);
  if (!ul) return;
  const count = reg?.door_count || 0;
  if (count === 0) {
    ul.innerHTML = `<li class="list-empty muted">No doors detected in this image.</li>`;
    return;
  }
  const items = Array.from(
    { length: count },
    (_, i) => `Door ${i + 1} detected — entry/exit point identified`,
  );
  ul.innerHTML = items
    .map(
      (t) => `
    <li class="list-item">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" width="14" height="14"><polyline points="20 6 9 17 4 12"/></svg>
      <span>${_esc(t)}</span>
    </li>`,
    )
    .join("");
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
