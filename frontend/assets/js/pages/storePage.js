/**
 * storePage.js
 * ─────────────
 * Responsibilities:
 *  - Fetch categories and render filter tabs
 *  - Fetch products (optionally by category) and render the grid
 *  - Handle category tab clicks
 *
 * Does NOT fetch, validate, or display upload results — that's scanner.js.
 */

import { fetchCategories, fetchProducts } from "../api/productsApi.js";
import { productCard } from "../components/productCard.js";
import { toastError } from "../components/toast.js";

export async function initStorePage() {
  const tabsEl   = document.getElementById("category-tabs");
  const gridEl   = document.getElementById("product-grid");
  const countEl  = document.getElementById("product-count");

  if (!tabsEl || !gridEl) return;

  // Loading skeleton
  gridEl.innerHTML = renderSkeletons(6);

  // Fetch categories
  let categories = [];
  try {
    categories = await fetchCategories();
  } catch (err) {
    toastError("Could not load categories: " + err.message);
  }

  renderTabs(tabsEl, ["All", ...categories], async (selected) => {
    gridEl.innerHTML = renderSkeletons(6);
    await loadProducts(gridEl, countEl, selected === "All" ? null : selected);
  });

  await loadProducts(gridEl, countEl, null);
}

async function loadProducts(gridEl, countEl, category) {
  try {
    const products = await fetchProducts(category);
    if (countEl) countEl.textContent = `${products.length} product${products.length !== 1 ? "s" : ""}`;

    if (!products.length) {
      gridEl.innerHTML = `<p class="empty-state">No products found in this category.</p>`;
      return;
    }

    gridEl.innerHTML = products.map(p => productCard(p, { showBadge: !category })).join("");

    // Cart click handler
    gridEl.querySelectorAll("[data-add-to-cart]").forEach(btn => {
      btn.addEventListener("click", () => {
        const name = btn.closest(".product-card")?.querySelector(".product-card__name")?.textContent;
        import("../components/toast.js").then(({ toastSuccess }) =>
          toastSuccess(`${name ?? "Product"} added to cart!`)
        );
      });
    });
  } catch (err) {
    gridEl.innerHTML = `<p class="error-state">Failed to load products. Is the backend running?</p>`;
    toastError(err.message);
  }
}

function renderTabs(container, labels, onSelect) {
  container.innerHTML = labels.map((label, i) => `
    <button
      type="button"
      class="tab-btn ${i === 0 ? "tab-btn--active" : ""}"
      data-tab="${label}"
    >${label}</button>`).join("");

  container.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      container.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("tab-btn--active"));
      btn.classList.add("tab-btn--active");
      onSelect(btn.dataset.tab);
    });
  });
}

function renderSkeletons(n) {
  return Array.from({ length: n }, () => `
    <div class="product-card product-card--skeleton">
      <div class="skeleton skeleton--img"></div>
      <div class="product-card__body">
        <div class="skeleton skeleton--line" style="width:60%"></div>
        <div class="skeleton skeleton--line" style="width:85%;height:1.2rem;margin:.5rem 0"></div>
        <div class="skeleton skeleton--line" style="width:40%"></div>
      </div>
    </div>`).join("");
}
