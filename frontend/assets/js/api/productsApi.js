import { ROUTES } from "../../../config.js";
import { apiFetch } from "./apiClient.js";

const LOCAL_PRODUCTS = [
  { id: "p001", name: "Modern 3-Seat Sofa", category: "Living Room", price: 89000, tags: ["sofa", "modern", "neutral"], image_url: "./assets/images/living_room/sofas/sofas_modern_01.jpg" },
  { id: "p002", name: "L-Shaped Sectional Sofa", category: "Living Room", price: 120000, tags: ["sectional", "modern", "large"], image_url: "./assets/images/living_room/sectionals/sectionals_modern_01.jpg" },
  { id: "p003", name: "Glass Coffee Table", category: "Living Room", price: 22000, tags: ["table", "glass", "minimalist"], image_url: "./assets/images/living_room/coffee_tables/coffee_tables_modern_01.jpg" },
  { id: "p004", name: "Modern Accent Armchair", category: "Living Room", price: 35000, tags: ["chair", "accent", "modern"], image_url: "./assets/images/living_room/armchairs/armchairs_modern_01.jpg" },
  { id: "p005", name: "Wooden TV Unit", category: "Living Room", price: 45000, tags: ["storage", "wood", "modern"], image_url: "./assets/images/living_room/tv_stands/tv_stands_modern_01.jpg" },
  { id: "p006", name: "Queen Size Platform Bed", category: "Bedroom", price: 75000, tags: ["bed", "modern", "platform"], image_url: "./assets/images/bedroom/beds/beds_modern_03.jpg" },
  { id: "p007", name: "Wardrobe with Mirror", category: "Bedroom", price: 55000, tags: ["wardrobe", "storage", "mirror"], image_url: "./assets/images/bedroom/wardrobes/wardrobes_modern_01.jpg" },
  { id: "p008", name: "Bedside Table (Set of 2)", category: "Bedroom", price: 18000, tags: ["table", "bedroom", "storage"], image_url: "./assets/images/bedroom/nightstands/nightstands_modern_01.jpg" },
  { id: "p009", name: "Chest of Drawers", category: "Bedroom", price: 32000, tags: ["storage", "drawers", "modern"], image_url: "./assets/images/bedroom/chests_of_drawers/chests_of_drawers_modern_01.jpg" },
  { id: "p010", name: "Wooden Dining Table (6-seat)", category: "Dining Room", price: 65000, tags: ["dining", "table", "wood"], image_url: "./assets/images/dining_room_kitchen/dining_tables/dining_tables_modern_01.jpg" },
  { id: "p011", name: "Upholstered Dining Chair Set", category: "Dining Room", price: 28000, tags: ["dining", "chair", "upholstered"], image_url: "./assets/images/dining_room_kitchen/dining_chairs/dining_chairs_modern_01.jpg" },
  { id: "p012", name: "Bar Stool Set (2-pack)", category: "Dining Room", price: 16000, tags: ["stool", "bar", "modern"], image_url: "./assets/images/dining_room_kitchen/bar_stools/bar_stools_modern_01.jpg" },
  { id: "p013", name: "Ergonomic Office Chair", category: "Office", price: 32000, tags: ["chair", "ergonomic", "office"], image_url: "./assets/images/home_office/office_chairs/office_chairs_modern_01.jpg" },
  { id: "p014", name: "Minimalist Office Desk", category: "Office", price: 40000, tags: ["desk", "minimalist", "office"], image_url: "./assets/images/home_office/desks/desks_modern_01.jpg" },
  { id: "p015", name: "Modern Credenza", category: "Office", price: 25000, tags: ["storage", "credenza", "modern"], image_url: "./assets/images/home_office/credenzas/credenzas_modern_01.jpg" },
  { id: "p016", name: "Patio Dining Set (4-seat)", category: "Outdoor", price: 45000, tags: ["outdoor", "dining", "patio"], image_url: "./assets/images/outdoor/patio_dining_sets/patio_dining_sets_modern_01.jpg" },
  { id: "p017", name: "Chaise Lounge Chair", category: "Outdoor", price: 20000, tags: ["outdoor", "lounge", "garden"], image_url: "./assets/images/outdoor/chaise_lounges/chaise_lounges_modern_01.jpg" },
];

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

export async function fetchProductById(id) {
  try {
    return await apiFetch(ROUTES.productById(id));
  } catch {
    return LOCAL_PRODUCTS.find((p) => p.id === id) ?? null;
  }
}
