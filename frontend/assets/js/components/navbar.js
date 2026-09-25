/**
 * navbar.js — shared navbar + cart drawer component
 * Injected into every page via renderNavbar()
 */

import { cart } from "./cart.js";
import { PLACEHOLDER_IMG } from "../utils/placeholder.js";
import { currentTheme, toggleTheme } from "../utils/theme.js";
import { logoLockup } from "./logo.js";
import { trackVisit, trackSearch } from "../utils/track.js";
import { renderAnnouncement, initAnnouncement } from "./announcement.js";
import { initBackToTop } from "./backToTop.js";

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
    <header class="site-header" id="site-header">
    ${renderAnnouncement(depth)}
    <nav class="navbar">
      <div class="container navbar__inner">
        ${logoLockup(`${b}index.html`, { size: 30 })}

        <div class="navbar__links" id="nav-links">
          ${navLinks}
        </div>

        <!-- Search lives in the navbar so it works from any page. Submitting
             posts to the products page, which is the only place results can
             be shown with the rest of the filters intact; the drawer below
             shows matches as you type so a known product can be reached
             without that round trip. -->
        <form class="nav-search" id="nav-search" role="search"
              action="${b}pages/products.html" method="get"
              data-depth="${depth === "pages" ? "pages" : "root"}">
          <svg class="nav-search__icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>
          </svg>
          <input type="search" name="q" class="nav-search__input" id="nav-search-input"
                 placeholder="Search sofas, bedroom…" aria-label="Search furniture or room type"
                 autocomplete="off" role="combobox" aria-expanded="false"
                 aria-controls="nav-search-results" aria-autocomplete="list" />
          <div class="nav-search__drawer" id="nav-search-results" role="listbox" hidden></div>
        </form>

        <div class="navbar__actions">
          <!-- Both icons are always in the DOM and CSS shows the one that
               applies, so the control never has to be re-rendered and cannot
               fall out of step with the theme the page is actually in. -->
          <button class="theme-btn" id="theme-toggle" type="button"
                  aria-label="Switch theme" title="Switch theme">
            <svg class="theme-btn__sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <circle cx="12" cy="12" r="4.5"/>
              <path d="M12 1.5v2.5M12 20v2.5M4.2 4.2l1.8 1.8M18 18l1.8 1.8M1.5 12h2.5M20 12h2.5M4.2 19.8 6 18M18 6l1.8-1.8"/>
            </svg>
            <svg class="theme-btn__moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>
            </svg>
          </button>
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
    </header>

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

  initSearchDrawer();
  initThemeToggle();
  initAnnouncement();
  initBackToTop();
  trackHeaderHeight();
  // One per page load. The navbar is on every page, so this is the one
  // place it can live without being wired into each of them.
  trackVisit();
}

/**
 * Keep the page clear of the fixed header.
 *
 * The header's height is not a constant: the announcement bar may or may
 * not be there, it collapses when dismissed, and the navbar wraps at narrow
 * widths. So it is measured rather than hardcoded, published as a custom
 * property, and the stylesheet uses that for both the body's top padding
 * and the scroll padding that keeps anchor targets out from under it.
 */
function trackHeaderHeight() {
  const header = document.getElementById("site-header");
  if (!header) return;

  const publish = () => {
    const h = Math.round(header.getBoundingClientRect().height);
    document.documentElement.style.setProperty("--header-h", `${h}px`);
  };

  publish();
  // Fires through the announcement bar's collapse as well as on resize,
  // so the padding follows the height down rather than jumping at the end.
  if (typeof ResizeObserver === "function") {
    new ResizeObserver(publish).observe(header);
  } else {
    window.addEventListener("resize", publish);
  }
}

/** Wire the dark/light switch and keep its label describing the next state. */
function initThemeToggle() {
  const btn = document.getElementById("theme-toggle");
  if (!btn) return;

  const describe = () => {
    // The label names what pressing it will do, not what is showing —
    // "Switch to light mode" is the useful thing to hear while in dark.
    const goingTo = currentTheme() === "light" ? "dark" : "light";
    const text = `Switch to ${goingTo} mode`;
    btn.setAttribute("aria-label", text);
    btn.setAttribute("title", text);
    btn.setAttribute("aria-pressed", String(currentTheme() === "light"));
  };

  btn.addEventListener("click", () => { toggleTheme(); describe(); });
  // Also fires when the OS changes while no explicit choice has been made.
  document.addEventListener("theme:changed", describe);
  describe();
}

/** How long to wait after the last keystroke before asking the server. */
const SEARCH_DEBOUNCE_MS = 220;
/** Below this a query matches most of the catalogue, so the drawer is noise. */
const MIN_SEARCH_LEN = 2;

/**
 * Live suggestions under the navbar search.
 *
 * Each row is a link to the product's detail page, so a match can be opened
 * directly rather than through the results page. Requests are debounced and
 * stamped with a sequence number: a slow reply for "so" must not overwrite
 * the results for "sofa" typed after it.
 */
function initSearchDrawer() {
  const form   = document.getElementById("nav-search");
  const input  = document.getElementById("nav-search-input");
  const drawer = document.getElementById("nav-search-results");
  if (!form || !input || !drawer) return;

  const fromRoot = form.dataset.depth !== "pages";
  const assetBase = fromRoot ? "" : "../";
  const pageBase  = fromRoot ? "pages/" : "";

  let timer = null;
  let seq = 0;

  const hide = () => {
    drawer.hidden = true;
    drawer.innerHTML = "";
    input.setAttribute("aria-expanded", "false");
  };

  const show = (html) => {
    drawer.innerHTML = html;
    drawer.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };

  const run = async (term) => {
    const mine = ++seq;
    show(`<p class="nav-search__note">Searching…</p>`);
    const { searchProducts } = await import("../api/productsApi.js");
    const rows = await searchProducts(term);
    if (mine !== seq) return;          // a newer query has already answered
    if (!rows.length) {
      show(`<p class="nav-search__note">No matches for “${esc(term)}”.</p>`);
      return;
    }
    const items = rows.map((p) => `
      <a class="nav-search__item" role="option"
         href="${pageBase}product-detail.html?id=${encodeURIComponent(p.id)}">
        <img class="nav-search__thumb" src="${esc(`${assetBase}${String(p.image_url || "").replace("./", "")}`)}"
             alt="" loading="lazy"
             onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}'" />
        <span class="nav-search__text">
          <span class="nav-search__name">${esc(p.name)}</span>
          <span class="nav-search__meta">${esc(p.category)} · Rs. ${Number(p.price).toLocaleString("en-PK")}</span>
        </span>
      </a>`).join("");
    show(`${items}
      <button type="submit" class="nav-search__all">See all results for “${esc(term)}”</button>`);
  };

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const term = input.value.trim();
    if (term.length < MIN_SEARCH_LEN) { hide(); return; }
    timer = setTimeout(() => run(term), SEARCH_DEBOUNCE_MS);
  });

  input.addEventListener("focus", () => {
    if (input.value.trim().length >= MIN_SEARCH_LEN && drawer.innerHTML) {
      drawer.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }
  });

  // A click inside the drawer is a navigation, so it must not be treated as
  // a click away — hence the containment check rather than a blur handler.
  document.addEventListener("click", (event) => {
    if (!form.contains(event.target)) hide();
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hide();
  });
  form.addEventListener("submit", () => {
    trackSearch(input.value);
    hide();
  });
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
           onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}'" />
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
