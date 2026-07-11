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

export const cart = {
  get items() { return load(); },

  add(product) {
    const items = load();
    if (!items.find(i => i.id === product.id)) {
      items.push(product);
      save(items);
      notify();
    }
  },

  remove(id) {
    const items = load().filter(i => i.id !== id);
    save(items);
    notify();
  },

  has(id) { return load().some(i => i.id === id); },

  clear() { save([]); notify(); },
};
