export function createProductCard(product) {
  return `
    <article class="product-card" data-id="${product.id}">

        <div class="product-image">

            <img src="${product.image}" alt="${product.name}">

            <span class="product-badge ${product.badge
              .toLowerCase()
              .replace(/\s+/g, "-")}">
                ${product.badge}
            </span>

            <div class="product-actions">

                <button class="icon-btn wishlist-btn" aria-label="Wishlist">
                    <i data-lucide="heart"></i>
                </button>

                <button class="icon-btn preview-btn" aria-label="Quick View">
                    <i data-lucide="eye"></i>
                </button>

            </div>

            <div class="product-overlay"></div>

        </div>

        <div class="product-content">

            <span class="product-category">

                ${product.category}

            </span>

            <h3 class="product-title">

                ${product.name}

            </h3>

            <div class="product-rating">

                <div class="stars">

                    <i data-lucide="star"></i>
                    <i data-lucide="star"></i>
                    <i data-lucide="star"></i>
                    <i data-lucide="star"></i>
                    <i data-lucide="star"></i>

                </div>

                <span>${product.rating}</span>

                <small>${product.reviews} Reviews</small>

            </div>

            <div class="product-price">

                ${product.price}

            </div>

        </div>

    </article>
  `;
}
