import { renderFooter } from "./components/footer.js";
import { renderCategories, renderProducts } from "./pages/home.js";

document.getElementById("footer").innerHTML = renderFooter();

renderCategories();
renderProducts();

const menuToggle = document.getElementById("menuToggle");
const navMenu = document.querySelector(".nav-menu");

if (menuToggle && navMenu) {
  menuToggle.addEventListener("click", () => {
    navMenu.classList.toggle("active");
  });
}

lucide.createIcons();
