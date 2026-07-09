import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

export const fetchCategories  = ()        => apiFetch(ROUTES.productCategories);
export const fetchProducts    = (cat)     => apiFetch(cat ? `${ROUTES.products}?category=${encodeURIComponent(cat)}` : ROUTES.products);
export const fetchProductById = (id)      => apiFetch(ROUTES.productById(id));
