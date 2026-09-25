/**
 * Dark / light theme.
 *
 * The stylesheet does the work: every page is built on semantic tokens, and
 * `[data-theme="light"]` restates them. All this has to do is put the
 * attribute on <html> and remember the choice.
 *
 * The attribute is also set by a tiny inline script in each page's <head>,
 * before any stylesheet is applied. Doing it here alone would mean the dark
 * palette paints first and the page flashes to light on load — the flash is
 * only avoidable by running before first paint, which a module cannot.
 */

const STORAGE_KEY = "srm_theme";
const DARK = "dark";
const LIGHT = "light";

/** The stored choice, or null when the visitor has never chosen. */
function stored() {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === DARK || value === LIGHT ? value : null;
  } catch {
    return null;          // private mode, blocked storage
  }
}

/** What the page should be showing right now. */
export function currentTheme() {
  return document.documentElement.dataset.theme === LIGHT ? LIGHT : DARK;
}

export function applyTheme(theme) {
  const next = theme === LIGHT ? LIGHT : DARK;
  // Dark is the default palette, so it is the absence of the attribute
  // rather than a value — one less thing that can disagree with the CSS.
  if (next === LIGHT) document.documentElement.dataset.theme = LIGHT;
  else delete document.documentElement.dataset.theme;

  try { localStorage.setItem(STORAGE_KEY, next); } catch { /* not fatal */ }
  document.dispatchEvent(new CustomEvent("theme:changed", { detail: { theme: next } }));
  return next;
}

export function toggleTheme() {
  return applyTheme(currentTheme() === LIGHT ? DARK : LIGHT);
}

/**
 * Resolve the theme for a page that has just loaded.
 *
 * Dark is the default rather than the operating system's preference: the
 * site is designed dark-first, the catalogue renders are transparent PNGs
 * lit for a dark ground, and most visitors run their OS in light — so
 * following the system would show the wrong design to nearly everyone.
 * Light is offered, not assumed, and an explicit choice always wins.
 */
export function initTheme() {
  const theme = stored() ?? DARK;
  if (theme === LIGHT) document.documentElement.dataset.theme = LIGHT;
  else delete document.documentElement.dataset.theme;
  return currentTheme();
}

/** The inline copy for <head>, kept here so the two cannot drift apart. */
export const HEAD_SNIPPET =
  `(function(){try{if(localStorage.getItem('${STORAGE_KEY}')==='${LIGHT}')` +
  `document.documentElement.dataset.theme='${LIGHT}';}catch(e){}})();`;
