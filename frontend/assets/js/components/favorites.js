/**
 * favorites.js — the shopper's favourites, kept in this browser.
 *
 * No accounts exist, so like the cart this lives in localStorage
 * (`srm_favorites`, a list of product ids). It survives refreshes and
 * restarts, and is per browser: it does not follow the shopper to another
 * device. Every change fires "favorites:changed" on the document, and a
 * change made in another tab (the `storage` event) fires it here too, so
 * every heart, the navbar count and the favourites page stay in step.
 */
import { add, remove, toggle, has, normalize } from "../utils/favoritesLogic.js";

const STORAGE_KEY = "srm_favorites";

function load() {
  try {
    return normalize(JSON.parse(localStorage.getItem(STORAGE_KEY)));
  } catch {
    return [];
  }
}
function save(list) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
    return true;
  } catch {
    return false; // storage blocked or full: the caller says so
  }
}
function notify() {
  try {
    document.dispatchEvent(new CustomEvent("favorites:changed"));
  } catch {}
}

try {
  window.addEventListener("storage", (e) => {
    if (e.key === STORAGE_KEY || e.key === null) notify();
  });
} catch {}

export const favorites = {
  get ids() {
    return load();
  },
  get count() {
    return load().length;
  },
  has: (id) => has(load(), id),

  /** {favorite, full, saved}: the state after the call. */
  toggle(id) {
    const r = toggle(load(), id);
    const saved = save(r.list);
    if (saved) notify();
    return { favorite: saved && r.favorite, full: r.full, saved };
  },
  add(id) {
    const r = add(load(), id);
    if (r.changed && save(r.list)) notify();
    return r;
  },
  remove(id) {
    const r = remove(load(), id);
    if (r.changed && save(r.list)) notify();
    return r;
  },
};

/**
 * Make every heart button under `root` show the current state. Buttons carry
 * data-fav-id (and data-fav-name for the accessible label).
 */
export function syncFavoriteButtons(root = document) {
  const saved = new Set(load());
  root.querySelectorAll("[data-fav-id]").forEach((btn) => {
    const on = saved.has(Number(btn.dataset.favId));
    const name = btn.dataset.favName || "this product";
    btn.classList.toggle("is-fav", on);
    btn.setAttribute("aria-pressed", String(on));
    btn.setAttribute("aria-label", on ? `Remove ${name} from favorites` : `Add ${name} to favorites`);
    btn.title = on ? "Remove from favorites" : "Add to favorites";
    const text = btn.querySelector("[data-fav-text]");
    if (text) text.textContent = on ? "Saved to favorites" : "Save to favorites";
  });
}

let wired = false;
/**
 * One document-level listener for every heart on any page (cards drawn later
 * included) and one for keeping all hearts in step. Safe to call repeatedly.
 */
export function initFavoriteButtons(onMessage = () => {}) {
  if (wired) {
    syncFavoriteButtons();
    return;
  }
  wired = true;
  document.addEventListener("click", (event) => {
    const btn = event.target.closest?.("[data-fav-id]");
    if (!btn) return;
    // A heart on a card must not follow the card's link.
    event.preventDefault();
    event.stopPropagation();
    const r = favorites.toggle(btn.dataset.favId);
    if (!r.saved) onMessage("Could not save favorites (browser storage is blocked).", "error");
    else if (r.full) onMessage("Your favorites list is full. Remove one to add another.", "error");
    else onMessage(r.favorite ? "Added to favorites" : "Removed from favorites", "ok");
  }, true);
  document.addEventListener("favorites:changed", () => syncFavoriteButtons());
  syncFavoriteButtons();
}
