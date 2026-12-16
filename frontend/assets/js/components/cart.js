/**
 * cart.js — simple persisted cart
 */

import {
  addItem,
  setQuantity,
  removeItem,
  normalize,
  unitCount,
  cartTotal,
} from "../utils/cartLogic.js";

const STORAGE_KEY = "srm_cart";

function load() {
  try {
    // Entries saved before quantities existed come back as quantity 1.
    return normalize(JSON.parse(localStorage.getItem(STORAGE_KEY)) || []);
  } catch {
    return [];
  }
}
function save(items) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {}
}
function notify() {
  try {
    document.dispatchEvent(new CustomEvent("cart:changed"));
  } catch {}
}

/**
 * Ids arrive in two forms and have to compare equal.
 *
 * The API returns integers, but anything that has been through a DOM
 * attribute comes back a string — `data-id="35"` reads as "35", never 35.
 * A strict comparison between those is always false, which is why removing
 * an item silently did nothing: the filter kept every row.
 */
const key = (id) => String(id ?? "");

export const cart = {
  get items() {
    return load();
  },

  /** Units across all rows (what the badge shows). */
  get count() {
    return unitCount(load());
  },

  get total() {
    return cartTotal(load());
  },

  /**
   * Add `qty` units; an item already there has its quantity raised, up to
   * its stock. Returns {added, capped, blocked} so the caller can say so.
   */
  add(product, qty = 1) {
    const r = addItem(load(), product, qty);
    if (r.added > 0) {
      save(r.items);
      notify();
    }
    return { added: r.added, capped: r.capped, blocked: r.blocked };
  },

  setQuantity(id, qty) {
    save(setQuantity(load(), id, qty));
    notify();
  },

  quantityOf(id) {
    return load().find((i) => key(i.id) === key(id))?.quantity ?? 0;
  },

  remove(id) {
    save(removeItem(load(), id));
    notify();
  },

  has(id) {
    return load().some((i) => key(i.id) === key(id));
  },

  clear() {
    save([]);
    notify();
  },
};
