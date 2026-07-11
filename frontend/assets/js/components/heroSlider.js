// Vanilla JS auto-rotating hero slider.
// Expects markup:
// <div class="hero-slider" id="hero-slider">
//   <div class="hero-slider__track">
//     <div class="hero-slider__slide"> ... </div>  x N
//   </div>
//   <button class="hero-slider__arrow hero-slider__arrow--prev">...</button>
//   <button class="hero-slider__arrow hero-slider__arrow--next">...</button>
//   <div class="hero-slider__dots"></div>
// </div>
export function initHeroSlider(selector = "#hero-slider", opts = {}) {
  const root = typeof selector === "string" ? document.querySelector(selector) : selector;
  if (!root) return;

  const track  = root.querySelector(".hero-slider__track");
  const slides = Array.from(root.querySelectorAll(".hero-slider__slide"));
  const dotsWrap = root.querySelector(".hero-slider__dots");
  const prevBtn = root.querySelector(".hero-slider__arrow--prev");
  const nextBtn = root.querySelector(".hero-slider__arrow--next");
  if (!track || slides.length < 2) return;

  const interval = opts.interval ?? 5000;
  let current = 0;
  let timer = null;

  // Build dots
  let dots = [];
  if (dotsWrap) {
    dotsWrap.innerHTML = slides.map((_, i) =>
      `<button class="carousel-dot${i === 0 ? " active" : ""}" type="button" aria-label="Go to slide ${i + 1}"></button>`
    ).join("");
    dots = Array.from(dotsWrap.children);
    dots.forEach((dot, i) => dot.addEventListener("click", () => goTo(i)));
  }

  function render() {
    track.style.transform = `translateX(-${current * 100}%)`;
    dots.forEach((d, i) => d.classList.toggle("active", i === current));
  }

  function goTo(i) {
    current = (i + slides.length) % slides.length;
    render();
    restart();
  }
  function next() { goTo(current + 1); }
  function prev() { goTo(current - 1); }

  function restart() {
    if (timer) clearInterval(timer);
    timer = setInterval(next, interval);
  }

  prevBtn && prevBtn.addEventListener("click", prev);
  nextBtn && nextBtn.addEventListener("click", next);

  root.addEventListener("mouseenter", () => timer && clearInterval(timer));
  root.addEventListener("mouseleave", restart);

  // Touch swipe
  let touchStartX = null;
  root.addEventListener("touchstart", (e) => { touchStartX = e.touches[0].clientX; }, { passive: true });
  root.addEventListener("touchend", (e) => {
    if (touchStartX === null) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    if (Math.abs(dx) > 40) dx < 0 ? next() : prev();
    touchStartX = null;
  }, { passive: true });

  root.setAttribute("tabindex", "0");
  root.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") next();
    if (e.key === "ArrowLeft") prev();
  });

  render();
  restart();
}
