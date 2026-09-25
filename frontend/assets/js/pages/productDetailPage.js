/**
 * productDetailPage.js
 * ─────────────────────
 * Boots the Product Detail page (pages/product-detail.html):
 *  - Reads ?id= from the URL, fetches that product
 *  - Renders gallery, info panel, accordion sections, related products
 *  - Wires quantity stepper, Add to Cart / Buy Now, thumbnail gallery, accordions
 */

import { fetchProductById, fetchProducts } from "../api/productsApi.js";
import { productCard, initCartButtons }    from "../components/productCard.js";
import { initScrollReveal }         from "../utils/scrollReveal.js";
import { cart }                     from "../components/cart.js";
import { toastSuccess, toastError } from "../components/toast.js";
import { PLACEHOLDER_IMG } from "../utils/placeholder.js";
import { initModel3dButtons } from "../components/model3dViewer.js";
import { trackView } from "../utils/track.js";
import { initReviews, ratingLineHTML } from "../components/reviews.js?v=1";

let root, relatedSection, relatedGrid, crumbName;

export function initProductDetailPage() {
  root           = document.getElementById("pd-root");
  relatedSection = document.getElementById("pd-related-section");
  relatedGrid    = document.getElementById("pd-related-grid");
  crumbName      = document.getElementById("pd-breadcrumb-name");

  const productId = new URLSearchParams(location.search).get("id");
  load(productId);
}

async function load(productId) {
  if (!productId) {
    root.innerHTML = `<p class="error-state">No product specified.</p>`;
    return;
  }

  let product;
  try {
    product = await fetchProductById(productId);
  } catch (err) {
    root.innerHTML = `<p class="error-state">Failed to load product. Is the backend running?</p>`;
    return;
  }

  // Counted only once the product actually resolved, so a bad id in the URL
  // does not register as interest in something that is not there.
  if (product) trackView(product.id);

  if (!product) {
    root.innerHTML = `<p class="error-state">Product not found.</p>`;
    return;
  }

  document.title = `${product.name} — SmartRoomMatch`;
  crumbName.textContent = product.name;

  renderProduct(product);
  loadRelated(product);
}

/* ── Build a small thumbnail set from the product's own image
   (main + numbered siblings following the "..._01.jpg" naming convention
   already used across assets/images). Broken thumbnails are dropped silently. */
function buildGallery(imgSrc) {
  const match = imgSrc.match(/^(.*_)(\d{2})(\.\w+)$/);
  if (!match) return [imgSrc];
  const [, prefix, num, ext] = match;
  const base = parseInt(num, 10);
  const variants = [base, base + 1, base + 2, base - 1]
    .filter((n) => n > 0)
    .map((n) => `${prefix}${String(n).padStart(2, "0")}${ext}`);
  return [imgSrc, ...variants.filter((v) => v !== imgSrc)];
}

function renderProduct(product) {
  const imgSrc = `../${product.image_url.replace("./", "")}`;
  const fallback = PLACEHOLDER_IMG;
  const gallery = buildGallery(imgSrc);
  const price = `Rs. ${Number(product.price).toLocaleString("en-PK")}`;
  const tags = product.tags || [];

  root.innerHTML = `
    <div class="pd-layout" data-reveal="fade">
      <!-- Gallery -->
      <div class="pd-gallery">
        <div class="pd-gallery__main">
          <img id="pd-main-img" src="${e(gallery[0])}" alt="${e(product.name)}"
               onerror="this.src='${fallback}'" />
        </div>
        ${gallery.length > 1 ? `
          <div class="pd-gallery__thumbs" id="pd-thumbs">
            ${gallery.map((src, i) => `
              <button type="button" class="pd-thumb ${i === 0 ? "pd-thumb--active" : ""}" data-src="${e(src)}">
                <img src="${e(src)}" alt="${e(product.name)} thumbnail ${i + 1}"
                     onerror="this.closest('.pd-thumb').remove()" />
              </button>`).join("")}
          </div>` : ""}
      </div>

      <!-- Info -->
      <div class="pd-info">
        <p class="pd-info__category">${e(product.category)}</p>
        <h1 class="pd-info__title">${e(product.name)}</h1>

        <div class="pd-info__rating" id="pd-rating"><span class="pd-rating-count">Loading reviews…</span></div>

        <p class="pd-info__price">${price}</p>

        <p class="pd-info__desc">
          A ${e(product.category).toLowerCase()} piece crafted for comfort and everyday elegance.
          ${tags.length ? `Designed with a ${tags.slice(0, 3).join(", ")} character, it blends naturally into a modern home while remaining durable enough for daily use.` : ""}
        </p>

        ${tags.length ? `
          <div class="pd-tags">
            ${tags.map((t) => `<span class="pd-tag">${e(t)}</span>`).join("")}
          </div>` : ""}

        <!-- Options -->
        <div class="pd-options">
          <div class="pd-option-group">
            <label>Finish</label>
            <div class="pd-swatches" id="pd-finish">
              <button type="button" class="pd-swatch pd-swatch--active" data-finish="Natural" style="background:#A67C52" title="Natural"></button>
              <button type="button" class="pd-swatch" data-finish="Walnut" style="background:#6B4F3A" title="Walnut"></button>
              <button type="button" class="pd-swatch" data-finish="Charcoal" style="background:#3F3A36" title="Charcoal"></button>
            </div>
          </div>

          <div class="pd-option-group">
            <label>Quantity</label>
            <div class="pd-qty">
              <button type="button" class="pd-qty__btn" id="pd-qty-minus" aria-label="Decrease quantity">−</button>
              <input type="text" id="pd-qty-val" value="1" readonly inputmode="numeric" />
              <button type="button" class="pd-qty__btn" id="pd-qty-plus" aria-label="Increase quantity">+</button>
            </div>
          </div>
        </div>

        <!-- Actions -->
        <div class="pd-actions">
          <button class="btn btn--primary btn--lg pd-add-to-cart" id="pd-add-cart" type="button">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 01-8 0"/></svg>
            <span>Add to Cart</span>
          </button>
          <button class="btn btn--accent btn--lg pd-buy-now" id="pd-buy-now" type="button">
            Buy Now
          </button>
        </div>
        ${product.model_url ? `
        <!-- The product is a 3D model, so it can be inspected rather than
             only looked at. Full width because on this page it is a primary
             thing to do, not a corner affordance as it is on a card. -->
        <button type="button" class="btn btn--outline btn--lg pd-view-3d"
                data-model-src="${product.model_url}"
                data-model-name="${String(product.name).replace(/"/g, "&quot;")}"
                data-model-depth="../">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M12 2 3 7v10l9 5 9-5V7z"/><path d="M3 7l9 5 9-5M12 12v10"/>
          </svg>
          <span>View in 3D</span>
        </button>` : ""}

        <!-- Trust badges -->
        <div class="pd-trust">
          <div class="pd-trust__item">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 12V8H6a2 2 0 010-4h12v4"/><path d="M4 6v12a2 2 0 002 2h14v-4"/><path d="M18 12a2 2 0 000 4h4v-4z"/></svg>
            Cash on delivery
          </div>
          <div class="pd-trust__item">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="3" width="15" height="13"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>
            Free delivery in major cities
          </div>
          <div class="pd-trust__item">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 12l2 2 4-4"/><circle cx="12" cy="12" r="10"/></svg>
            7-day easy returns
          </div>
        </div>

        <!-- Accordion -->
        <div class="pd-accordion" id="pd-accordion">
          ${accordionItem("Description", `A ${e(product.category).toLowerCase()} favourite — ${e(product.name)} is built with quality materials and finished for a premium look that fits seamlessly into any modern interior.`, true)}
          ${accordionItem("Specifications", `
            <ul class="pd-spec-list">
              <li><span>Category</span><span>${e(product.category)}</span></li>
              <li><span>Product ID</span><span>${e(product.id)}</span></li>
              ${product.width_cm && product.depth_cm ? `<li><span>Dimensions</span><span>${e(product.width_cm)} × ${e(product.depth_cm)} × ${e(product.height_cm)} cm (W × D × H)</span></li>` : ""}
              ${tags.length ? `<li><span>Style</span><span>${tags.map(e).join(", ")}</span></li>` : ""}
              <li><span>Assembly</span><span>Minimal assembly required</span></li>
            </ul>`)}
          ${accordionItem("Shipping &amp; Returns", `Standard delivery takes 5–9 business days depending on your city. Items can be returned within 7 days of delivery if unused and in original packaging.`)}
        </div>
      </div>
    </div>
    <section class="pd-reviews" id="pd-reviews" aria-label="Customer reviews"></section>`;

  initScrollReveal(root);
  initGallery();
  initQuantity();
  initAccordion();
  initActions(product);
  initModel3dButtons(document, "../");
  initReviews(document.getElementById("pd-reviews"), product.id, (summary) => {
    const line = document.getElementById("pd-rating");
    if (line) line.innerHTML = ratingLineHTML(summary);
  });
}

function accordionItem(title, bodyHtml, open = false) {
  return `
    <div class="pd-accordion__item ${open ? "pd-accordion__item--open" : ""}">
      <button type="button" class="pd-accordion__head">
        <span>${title}</span>
        <svg class="pd-accordion__icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
      </button>
      <div class="pd-accordion__panel">
        <div class="pd-accordion__panel-inner">${bodyHtml}</div>
      </div>
    </div>`;
}

/* ── Gallery: click thumbnail → fade-swap main image ── */
function initGallery() {
  const main   = document.getElementById("pd-main-img");
  const thumbs = document.querySelectorAll(".pd-thumb");
  if (!main || !thumbs.length) return;

  thumbs.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.classList.contains("pd-thumb--active")) return;
      thumbs.forEach((b) => b.classList.remove("pd-thumb--active"));
      btn.classList.add("pd-thumb--active");

      main.classList.add("pd-fade-out");
      setTimeout(() => {
        main.src = btn.dataset.src;
        main.classList.remove("pd-fade-out");
      }, 180);
    });
  });
}

/* ── Quantity stepper ── */
function initQuantity() {
  const val   = document.getElementById("pd-qty-val");
  const minus = document.getElementById("pd-qty-minus");
  const plus  = document.getElementById("pd-qty-plus");
  if (!val) return;

  minus.addEventListener("click", () => {
    val.value = Math.max(1, parseInt(val.value, 10) - 1);
  });
  plus.addEventListener("click", () => {
    val.value = Math.min(20, parseInt(val.value, 10) + 1);
  });

  document.querySelectorAll(".pd-swatch").forEach((s) => {
    s.addEventListener("click", () => {
      document.querySelectorAll(".pd-swatch").forEach((x) => x.classList.remove("pd-swatch--active"));
      s.classList.add("pd-swatch--active");
    });
  });
}

/* ── Accordion expand/collapse ── */
function initAccordion() {
  document.querySelectorAll(".pd-accordion__head").forEach((head) => {
    head.addEventListener("click", () => {
      head.closest(".pd-accordion__item").classList.toggle("pd-accordion__item--open");
    });
  });
}

/* ── Add to Cart / Buy Now ── */
function initActions(product) {
  const imgSrc = `../${product.image_url.replace("./", "")}`;
  const cartProduct = { ...product, image_url: imgSrc };

  const addBtn = document.getElementById("pd-add-cart");
  const buyBtn = document.getElementById("pd-buy-now");

  const addToCart = () => {
    if (!cart.has(product.id)) {
      cart.add(cartProduct);
      toastSuccess(`${product.name} added to cart!`);
    }
    addBtn.classList.add("in-cart");
    addBtn.querySelector("span").textContent = "Added to Cart";
  };

  addBtn.addEventListener("click", () => {
    addBtn.classList.add("pd-btn-pop");
    setTimeout(() => addBtn.classList.remove("pd-btn-pop"), 300);
    addToCart();
  });

  buyBtn.addEventListener("click", () => {
    buyBtn.classList.add("pd-btn-pop");
    setTimeout(() => buyBtn.classList.remove("pd-btn-pop"), 300);
    addToCart();
    toastSuccess("Redirecting to checkout…");
    setTimeout(() => { window.location.href = "./checkout.html"; }, 400);
  });

  if (cart.has(product.id)) {
    addBtn.classList.add("in-cart");
    addBtn.querySelector("span").textContent = "Added to Cart";
  }
}

/* ── Related products (same category, excluding current) ── */
async function loadRelated(product) {
  try {
    const all = await fetchProducts(product.category);
    const related = all.filter((p) => p.id !== product.id).slice(0, 4);

    if (!related.length) return;

    relatedSection.style.display = "";
    relatedGrid.innerHTML = related
      .map((p, i) => productCard(p, { showBadge: false, depth: "pages", revealDelay: i * 60 }))
      .join("");
    initCartButtons(relatedGrid);
    initScrollReveal(relatedGrid);
  } catch (err) {
    /* related products are a bonus section — fail silently, keep it hidden */
  }
}

function e(s) {
  const d = document.createElement("div");
  d.textContent = String(s ?? "");
  return d.innerHTML;
}
