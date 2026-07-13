import { cart } from "./cart.js";
import { toastSuccess } from "./toast.js";
import { initPageTransitions } from "../utils/pageTransition.js";

export function productCard(p, opts = {}) {
  const depth  = opts.depth === "root" ? "" : "../";
  // Where does the detail page live relative to the page this card is rendered on?
  const detailHref = (opts.depth === "root" ? "pages/" : "") + `product-detail.html?id=${encodeURIComponent(p.id)}`;
  const price  = `Rs. ${Number(p.price).toLocaleString("en-PK")}`;
  const inCart = cart.has(p.id);
  const imgSrc = `${depth}${p.image_url.replace("./","")}`;
  const fallback = `${depth}assets/images/bedroom/beds/beds_modern_01.jpg`;
  const safeProduct = encodeURIComponent(JSON.stringify({ ...p, image_url: imgSrc }));

  const revealAttr = opts.reveal === false ? "" : ` data-reveal data-reveal-delay="${Number(opts.revealDelay || 0)}"`;

  return `
    <article class="product-card"${revealAttr} data-id="${e(p.id)}">
      <a class="product-card__link" href="${e(detailHref)}" aria-label="View ${e(p.name)} details">
        <div class="product-card__img-wrap">
          <img src="${e(imgSrc)}" alt="${e(p.name)}" loading="lazy"
               onerror="this.src='${fallback}'" />
          ${opts.showBadge ? `<span class="product-card__badge">${e(p.category)}</span>` : ""}
        </div>
        <div class="product-card__body">
          <p class="product-card__category">${e(p.category)}</p>
          <h3 class="product-card__name">${e(p.name)}</h3>
          <p class="product-card__price">${price}</p>
        </div>
      </a>
      <div class="product-card__body product-card__body--action">
        <button class="btn btn--primary btn--sm add-to-cart ${inCart ? "in-cart" : ""}"
                type="button" data-id="${e(p.id)}" data-product='${safeProduct}'>
          ${inCart
            ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg> Added`
            : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 01-8 0"/></svg> Add to Cart`}
        </button>
      </div>
    </article>`;
}

export function initCartButtons(root = document) {
  initPageTransitions(root);
  root.querySelectorAll(".add-to-cart:not(.in-cart)").forEach(btn => {
    btn.addEventListener("click", () => {
      const raw = btn.dataset.product;
      if (!raw) return;
      try {
        const product = JSON.parse(decodeURIComponent(raw));
        if (cart.has(product.id)) return;
        cart.add(product);
        btn.classList.add("in-cart");
        btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg> Added`;
        toastSuccess(`${product.name ?? "Product"} added to cart!`);
        // Update cart count badge
        const badge = document.getElementById("cart-count");
        if (badge) {
          const n = cart.items.length;
          badge.textContent = n;
          badge.style.display = "flex";
          badge.classList.add("bump");
          setTimeout(() => badge.classList.remove("bump"), 400);
        }
      } catch(err) { console.error("Cart error", err); }
    });
  });
}

function e(s) {
  const d = document.createElement("div");
  d.textContent = String(s ?? "");
  return d.innerHTML;
}
