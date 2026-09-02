/**
 * navbar.js — shared navbar + cart drawer component
 * Injected into every page via renderNavbar()
 */

import { cart } from "./cart.js";

const BASE = {
  fromRoot:  "",
  fromPages: "../",
};

export function renderNavbar(activePage = "home", depth = "root") {
  const b = depth === "pages" ? BASE.fromPages : BASE.fromRoot;
  const links = [
    { href: `${b}index.html`,           key: "home",     label: "Home" },
    { href: `${b}pages/products.html`,  key: "products", label: "Products" },
    { href: `${b}pages/scanner.html`,   key: "scanner",  label: "Room Scanner" },
    { href: `${b}pages/about.html`,     key: "about",    label: "About" },
  ];

  const navLinks = links.map(l => `
    <a href="${l.href}" class="nav-link${activePage === l.key ? " nav-link--active" : ""}">
      ${l.label}
    </a>`).join("");

  return `
    <nav class="navbar">
      <div class="container navbar__inner">
        <a href="${b}index.html" class="navbar__logo navbar__logo--link">
          <span class="logo-accent">Smart</span>RoomMatch
        </a>

        <div class="navbar__links" id="nav-links">
          ${navLinks}
        </div>

        <div class="navbar__actions">
          <button class="cart-btn" id="cart-toggle" aria-label="Open cart" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/>
              <line x1="3" y1="6" x2="21" y2="6"/>
              <path d="M16 10a4 4 0 01-8 0"/>
            </svg>
            <span class="cart-count" id="cart-count">0</span>
          </button>
          <a href="${b}pages/scanner.html" class="btn btn--primary">Scan Room</a>
          <button class="menu-toggle" id="menu-toggle" aria-label="Menu" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M3 12h18M3 6h18M3 18h18"/>
            </svg>
          </button>
        </div>
      </div>
    </nav>

    <!-- Cart overlay + drawer -->
    <div class="cart-overlay" id="cart-overlay"></div>
    <div class="cart-drawer" id="cart-drawer">
      <div class="cart-drawer__head">
        <h3>Your Cart</h3>
        <button class="cart-close" id="cart-close" type="button" aria-label="Close cart">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M18 6L6 18M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <div class="cart-drawer__body" id="cart-body"></div>
      <div class="cart-drawer__foot" id="cart-foot" style="display:none"></div>
    </div>`;
}

export function initNavbar() {
  // Mobile menu
  document.getElementById("menu-toggle")?.addEventListener("click", () => {
    document.getElementById("nav-links")?.classList.toggle("open");
  });

  // Cart open/close
  const toggle  = document.getElementById("cart-toggle");
  const overlay = document.getElementById("cart-overlay");
  const drawer  = document.getElementById("cart-drawer");
  const close   = document.getElementById("cart-close");

  const openCart  = () => { overlay.classList.add("open"); drawer.classList.add("open"); renderCart(); };
  const closeCart = () => { overlay.classList.remove("open"); drawer.classList.remove("open"); };

  toggle?.addEventListener("click", openCart);
  overlay?.addEventListener("click", closeCart);
  close?.addEventListener("click", closeCart);

  // Initial count
  updateCartCount();
  document.addEventListener("cart:changed", updateCartCount);
}

function updateCartCount() {
  const el = document.getElementById("cart-count");
  if (el) {
    const n = cart.items.length;
    el.textContent = n;
    el.style.display = n === 0 ? "none" : "flex";
  }
}

function renderCart() {
  const body = document.getElementById("cart-body");
  const foot = document.getElementById("cart-foot");
  if (!body) return;

  if (cart.items.length === 0) {
    body.innerHTML = `
      <div class="cart-empty">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/>
          <line x1="3" y1="6" x2="21" y2="6"/>
          <path d="M16 10a4 4 0 01-8 0"/>
        </svg>
        <p>Your cart is empty</p>
      </div>`;
    foot.style.display = "none";
    return;
  }

  body.innerHTML = cart.items.map(item => `
    <div class="cart-item">
      <img class="cart-item__img" src="${esc(item.image_url)}" alt="${esc(item.name)}"
           onerror="this.src='../assets/images/placeholder.png'" />
      <div class="cart-item__info">
        <p class="cart-item__name">${esc(item.name)}</p>
        <p class="cart-item__price">Rs. ${Number(item.price).toLocaleString("en-PK")}</p>
      </div>
      <button class="cart-item__remove" data-id="${esc(item.id)}" type="button" aria-label="Remove">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M18 6L6 18M6 6l12 12"/>
        </svg>
      </button>
    </div>`).join("");

  const total = cart.items.reduce((s, i) => s + i.price, 0);
  const checkoutHref = location.pathname.includes("/pages/") ? "./checkout.html" : "./pages/checkout.html";
  foot.style.display = "block";
  foot.innerHTML = `
    <div class="cart-total"><span>Total</span><span>Rs. ${total.toLocaleString("en-PK")}</span></div>
    <a class="btn btn--primary" href="${checkoutHref}" style="display:block;text-align:center;">
      Proceed to Checkout
    </a>`;

  // Remove items
  body.querySelectorAll("[data-id]").forEach(btn => {
    btn.addEventListener("click", () => {
      cart.remove(btn.dataset.id);
      updateCartCount();
      renderCart();
    });
  });
}

function esc(s) {
  const d = document.createElement("div"); d.textContent = String(s ?? ""); return d.innerHTML;
}

// Export so product cards can call it
export { updateCartCount };
