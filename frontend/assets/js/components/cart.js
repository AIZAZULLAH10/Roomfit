/**
 * cart.js — simple persisted cart
 */

const STORAGE_KEY = "srm_cart";

function load() {
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || []; }
  catch { return []; }
}
function save(items) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(items)); } catch {}
}
function notify() {
  try { document.dispatchEvent(new CustomEvent("cart:changed")); } catch {}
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
  get items() { return load(); },

  add(product) {
    const items = load();
    if (!items.find(i => key(i.id) === key(product.id))) {
      items.push(product);
      save(items);
      notify();
    }
  },

  remove(id) {
    const items = load().filter(i => key(i.id) !== key(id));
    save(items);
    notify();
  },

  has(id) { return load().some(i => key(i.id) === key(id)); },

  clear() { save([]); notify(); },
};
