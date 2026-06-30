import { categories } from "../data/categories.js";
import { createCategoryCard } from "../components/categoryCard.js";

export function renderCategories() {
  const container = document.getElementById("categories-grid");

  container.innerHTML = categories
    .map((category) => createCategoryCard(category))
    .join("");
}

import { products } from "../data/products.js";
import { createProductCard } from "../components/productCard.js";

export function renderProducts() {
  const container = document.getElementById("products-grid");

  container.innerHTML = products
    .map((product) => createProductCard(product))
    .join("");
}

renderProducts();
