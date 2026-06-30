console.log("scanner.js loaded");

import { createUploadArea } from "../components/uploadArea.js";
import { createImagePreview } from "../components/imagePreview.js";
import { createScannerTips } from "../components/scannerTips.js";
import { renderFooter } from "../components/footer.js";
import { renderNavbar } from "../components/navbar.js";
import { validateImage } from "../utils/fileValidator.js";
import { showMessage } from "../components/validationMessage.js";
import { uploadRoomImage } from "../services/api.js";

// ======================================
// Render Components
// ======================================

document.getElementById("navbar").innerHTML = renderNavbar();
document.getElementById("upload-area").innerHTML = createUploadArea();
document.getElementById("preview-area").innerHTML = createImagePreview();
document.getElementById("scanner-tips").innerHTML = createScannerTips();
document.getElementById("footer").innerHTML = renderFooter();

lucide.createIcons();

// ======================================
// State
// ======================================

let selectedFile = null;
let backendResponse = null;

// ======================================
// DOM Elements
// ======================================

const input = document.getElementById("room-image");
const dropZone = document.getElementById("drop-zone");
const preview = document.getElementById("preview-image");
const placeholder = document.getElementById("preview-placeholder");
const analyzeBtn = document.getElementById("analyze-btn");

// ======================================
// File Input
// ======================================

input.addEventListener("change", (event) => {
  const file = event.target.files[0];

  if (!file) return;

  handleUploadedFile(file);
});

// ======================================
// Drag & Drop
// ======================================

dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("drag-over");
});

dropZone.addEventListener("dragleave", () => {
  dropZone.classList.remove("drag-over");
});

dropZone.addEventListener("drop", (event) => {
  event.preventDefault();

  dropZone.classList.remove("drag-over");

  const file = event.dataTransfer.files[0];

  if (!file) return;

  handleUploadedFile(file);
});

// ======================================
// Preview Uploaded Image
// ======================================

function handleUploadedFile(file) {
  const validation = validateImage(file);

  if (!validation.valid) {
    showMessage(validation.message, "error");

    analyzeBtn.disabled = true;

    preview.classList.add("hidden");
    placeholder.classList.remove("hidden");

    selectedFile = null;

    return;
  }

  selectedFile = file;

  const reader = new FileReader();

  reader.onload = (event) => {
    preview.src = event.target.result;

    preview.classList.remove("hidden");
    placeholder.classList.add("hidden");

    analyzeBtn.disabled = false;

    showMessage("Image uploaded successfully. Click Analyze Room.", "success");
  };

  reader.readAsDataURL(file);
}

// ======================================
// Analyze Button
// ======================================

analyzeBtn.addEventListener("click", (event) => {
  event.preventDefault();
  analyzeRoom();
});

// ======================================
// Analyze Room
// ======================================

// async function analyzeRoom() {
//   if (!selectedFile) {
//     showMessage("Please upload a room image first.", "error");
//     return;
//   }

//   try {
//     analyzeBtn.disabled = true;
//     analyzeBtn.textContent = "Analyzing Room...";

//     const result = await uploadRoomImage(selectedFile);

//     backendResponse = result;

//     console.log("Backend Response:", result);

//     renderResults(result);

//     showMessage("Room analyzed successfully!", "success");
//   } catch (error) {
//     console.error(error);

//     showMessage(error.message || "Failed to analyze image.", "error");
//   } finally {
//     analyzeBtn.disabled = false;
//     analyzeBtn.textContent = "Analyze Room";
//   }
// }

async function analyzeRoom() {
  console.log("Analyze button clicked");

  if (!selectedFile) {
    console.log("No selected file");
    showMessage("Please upload a room image first.", "error");
    return;
  }

  try {
    console.log("Calling backend...");

    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing Room...";

    const result = await uploadRoomImage(selectedFile);

    console.log("Backend returned:");
    console.log(result);

    renderResults(result);

    console.log("renderResults finished");

    showMessage("Success", "success");
  } catch (err) {
    console.error("Backend Error:");
    console.error(err);
  } finally {
    console.log("Finally block");

    analyzeBtn.disabled = false;
    analyzeBtn.textContent = "Analyze Room";
  }
}

// ======================================
// Render AI Results
// ======================================

// function renderResults(result) {
//   const section = document.getElementById("analysis-section");

//   section.classList.remove("hidden");

//   // ==========================
//   // Images
//   // ==========================

//   document.getElementById("original-image").src = preview.src;

//   document.getElementById("processed-image").src =
//     "http://127.0.0.1:8000/" + result.processed_image.replaceAll("\\", "/");

//   // ==========================
//   // Room Information
//   // ==========================

//   document.getElementById("room-type").textContent =
//     result.analysis.room_type || "Unknown";

//   document.getElementById("room-style").textContent =
//     result.analysis.interior_style || "Unknown";

//   document.getElementById("lighting").textContent =
//     result.analysis.lighting || "Unknown";

//   document.getElementById("marker-info").textContent = result.markers_detected
//     ? `Detected (${result.marker_count})`
//     : "No Marker Found";

//   // ==========================
//   // Processing Status
//   // ==========================

//   const status = document.getElementById("status-list");

//   status.innerHTML = "";

//   addStatus(status, "Image Uploaded");
//   addStatus(status, "Image Validation");
//   addStatus(status, "OpenCV Image Processing");

//   if (result.markers_detected) {
//     addStatus(status, `Marker Detection (${result.marker_count})`);
//   } else {
//     addStatus(status, "No Marker Detected");
//   }

//   addStatus(status, "Gemini AI Analysis");
//   addStatus(status, "Room Recommendation Generated");

//   // ==========================
//   // Colors
//   // ==========================

//   renderColors(result.analysis.dominant_colors);

//   // ==========================
//   // Objects
//   // ==========================

//   renderList("object-list", result.analysis.objects);

//   // ==========================
//   // Empty Spaces
//   // ==========================

//   renderList("space-list", result.analysis.empty_spaces);

//   // ==========================
//   // Recommendations
//   // ==========================

//   renderList("recommendation-list", result.analysis.recommendations);

//   // ==========================
//   // Scroll
//   // ==========================

//   section.scrollIntoView({
//     behavior: "smooth",
//   });
// }

// function renderResults(result) {
//   console.log("========== renderResults ==========");

//   const section = document.getElementById("analysis-section");

//   console.log("Before:", section.className);

//   section.classList.remove("hidden");

//   console.log("After:", section.className);

//   console.log(section);
//   console.log("renderResults");

//   const section = document.getElementById("analysis-section");

//   section.classList.remove("hidden");

//   section.style.display = "block";

//   section.innerHTML = `
//         <h1 style="color:red">SUCCESS</h1>
//         <p>${result.analysis.room_type}</p>
//     `;
// }

function renderResults(result) {
  console.clear();

  console.log("========== renderResults ==========");

  const section = document.getElementById("analysis-section");

  console.log("Section:", section);
  console.log("Classes BEFORE:", section.className);

  section.classList.remove("hidden");
  section.style.display = "block";

  console.log("Classes AFTER:", section.className);

  section.innerHTML = `
      <div style="
        background:#ffffff;
        border:3px solid red;
        padding:40px;
        margin:40px;
        font-size:24px;
      ">
          <h1>SUCCESS</h1>
          <p>Room Type: ${result.analysis.room_type}</p>
      </div>
  `;

  console.log("InnerHTML added.");

  setTimeout(() => {
    console.log("----- AFTER 5 SECONDS -----");
    console.log("Classes:", section.className);
    console.log("Display:", getComputedStyle(section).display);
    console.log("HTML:", section.innerHTML);
  }, 5000);
}

// ======================================
// Render List
// ======================================

function renderList(elementId, items) {
  const list = document.getElementById(elementId);

  list.innerHTML = "";

  if (!items || items.length === 0) {
    list.innerHTML = "<li>No data available.</li>";

    return;
  }

  items.forEach((item) => {
    const li = document.createElement("li");

    li.textContent = "✓ " + item;

    list.appendChild(li);
  });
}

// ======================================
// Render Color Chips
// ======================================

function renderColors(colors) {
  const container = document.getElementById("color-list");

  container.innerHTML = "";

  if (!colors || colors.length === 0) {
    container.innerHTML = "<p>No colors detected.</p>";

    return;
  }

  colors.forEach((color) => {
    const chip = document.createElement("span");

    chip.className = "color-chip";

    chip.textContent = color;

    container.appendChild(chip);
  });
}

// ======================================
// Add Processing Status
// ======================================

function addStatus(parent, text) {
  const li = document.createElement("li");

  li.innerHTML = `
        <span style="
            display:inline-flex;
            align-items:center;
            justify-content:center;
            width:24px;
            height:24px;
            margin-right:10px;
            border-radius:50%;
            background:#22c55e;
            color:white;
            font-size:14px;
            font-weight:bold;
        ">✓</span>
        ${text}
    `;

  parent.appendChild(li);
}

window.addEventListener("beforeunload", () => {
  console.log("PAGE IS RELOADING");
});

const observer = new MutationObserver((mutations) => {
  console.log("DOM Mutation:", mutations);
});

observer.observe(document.body, {
  childList: true,
  subtree: true,
  attributes: true,
  attributeFilter: ["class", "style"],
});
