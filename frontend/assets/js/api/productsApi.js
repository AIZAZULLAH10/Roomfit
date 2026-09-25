import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

// The catalog is 3D models served by the API. There used to be a hardcoded
// product list here as an offline fallback; every image it referenced was a
// catalog photo, and those went when the catalog became meshes. A fallback
// that renders twenty broken tiles is worse than showing nothing, so the
// callers below now surface an empty result and the pages show their own
// empty state.
const LOCAL_PRODUCTS = [];

const localCategories = () => [...new Set(LOCAL_PRODUCTS.map((p) => p.category))].sort();
const localProducts = (cat) => cat ? LOCAL_PRODUCTS.filter((p) => p.category === cat) : LOCAL_PRODUCTS;
const asArray = (value, fallback) => Array.isArray(value) ? value : fallback;

export async function fetchCategories() {
  try {
    return asArray(await apiFetch(ROUTES.productCategories), localCategories());
  } catch {
    return localCategories();
  }
}

export async function fetchProducts(cat) {
  try {
    const products = await apiFetch(cat ? `${ROUTES.products}?category=${encodeURIComponent(cat)}` : ROUTES.products);
    return asArray(products, localProducts(cat));
  } catch {
    return localProducts(cat);
  }
}

/**
 * Products matching a free-text query, for the navbar's suggestion drawer.
 *
 * The same endpoint the products page uses, so a suggestion and the full
 * results page can never disagree about what matches. Capped here rather
 * than server-side because a drawer showing thirty rows is a scroll, not a
 * shortcut.
 */
export async function searchProducts(q, limit = 6) {
  const term = String(q ?? "").trim();
  if (!term) return [];
  try {
    const rows = await apiFetch(`${ROUTES.products}?q=${encodeURIComponent(term)}`);
    return asArray(rows, []).slice(0, limit);
  } catch {
    return [];
  }
}

/** Furniture types in the catalogue, optionally limited to one room. */
export async function fetchSubcategories(category) {
  try {
    const url = category
      ? `${ROUTES.products}/subcategories?category=${encodeURIComponent(category)}`
      : `${ROUTES.products}/subcategories`;
    return asArray(await apiFetch(url), []);
  } catch {
    return [];
  }
}

/**
 * Colours present in the catalogue, narrowed to a room and furniture type.
 *
 * Only colours that exist come back, each with a real swatch hex and a
 * count, so a picker built from this can never offer a colour that returns
 * nothing.
 */
export async function fetchColors(category, subcategory) {
  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (subcategory) params.set("subcategory", subcategory);
  const query = params.toString();
  try {
    return asArray(
      await apiFetch(`${ROUTES.products}/colors${query ? `?${query}` : ""}`), []);
  } catch {
    return [];
  }
}

export async function fetchProductById(id) {
  try {
    return await apiFetch(ROUTES.productById(id));
  } catch {
    return LOCAL_PRODUCTS.find((p) => p.id === id) ?? null;
  }
}
