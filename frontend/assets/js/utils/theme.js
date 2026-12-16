/**
 * Theme — single light palette.
 *
 * The site used to offer dark and light themes. The redesign has one warm
 * light palette (see the tokens in main.css), so this module only clears
 * any stored dark/light choice and keeps the old exports working for pages
 * that still import them.
 */

const STORAGE_KEY = "srm_theme";

export function currentTheme() {
  return "light";
}

export function applyTheme() {
  return "light";
}

export function toggleTheme() {
  return "light";
}

/** Called on every page load; removes leftovers from the two-theme design. */
export function initTheme() {
  delete document.documentElement.dataset.theme;
  try { localStorage.removeItem(STORAGE_KEY); } catch { /* not fatal */ }
  return "light";
}

/** Kept for compatibility; the inline head script is now a no-op. */
export const HEAD_SNIPPET = "";
