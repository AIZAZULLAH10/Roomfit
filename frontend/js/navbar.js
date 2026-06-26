const openToggle = document.querySelector(".open-toggle");
const closeToggle = document.querySelector(".close-toggle");
const navMenu = document.querySelector(".nav-bar");

openToggle.addEventListener("click", () => {
  navMenu.classList.add("active");
});

closeToggle.addEventListener("click", () => {
  navMenu.classList.remove("active");
});
