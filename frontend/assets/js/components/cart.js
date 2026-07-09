/**
 * cart.js — simple in-memory cart (persisted to sessionStorage)
 */

const STORAGE_KEY = "srm_cart";

function load() {
  try { return JSON.parse(sessionStorage.getItem(STORAGE_KEY)) || []; }
  catch { return []; }
}
function save(items) {
  try { sessionStorage.setItem(STORAGE_KEY, JSON.stringify(items)); } catch {}
}

export const cart = {
  get items() { return load(); },

  add(product) {
    const items = load();
    if (!items.find(i => i.id === product.id)) {
      items.push(product);
      save(items);
    }
  },

  remove(id) {
    const items = load().filter(i => i.id !== id);
    save(items);
  },

  has(id) { return load().some(i => i.id === id); },

  clear() { save([]); },
};
