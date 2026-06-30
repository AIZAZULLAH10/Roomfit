export function createCategoryCard(category) {
  return `
    <article class="category-card">

        <div class="category-image">

            <img src="${category.image}" alt="${category.name}">

        </div>

        <div class="category-content">

            <h3>${category.name}</h3>

            <p>${category.description}</p>

            <a href="#" class="category-link">

                Explore →

            </a>

        </div>

    </article>
  `;
}
