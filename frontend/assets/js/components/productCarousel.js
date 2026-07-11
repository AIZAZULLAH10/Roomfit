// Wraps an existing product grid/container into a horizontally
// swipeable scroll-snap carousel with prev/next arrow buttons.
// Does NOT touch card markup, data, or click handlers — purely
// adds navigation affordances around the existing container.
export function initProductCarousel(containerSelector = "#featured-grid") {
  const container = typeof containerSelector === "string"
    ? document.querySelector(containerSelector)
    : containerSelector;
  if (!container) return;

  // Avoid double-wrapping if called twice
  if (container.closest(".carousel-wrap")) return setupArrows(container.closest(".carousel-wrap"));

  // Inject CSS directly to bypass aggressive browser caching
  if (!document.getElementById("carousel-injected-styles")) {
    const style = document.createElement("style");
    style.id = "carousel-injected-styles";
    style.textContent = `
      .carousel-wrap {
        position: relative; display: flex; flex-direction: column !important;
      }
      .carousel-wrap .carousel-track {
        width: 100%; min-width: 0;
        display: flex; overflow-x: auto; gap: 1.75rem;
        scroll-snap-type: x mandatory;
        scrollbar-width: none; -ms-overflow-style: none;
        padding: 1rem 0;
      }
      .carousel-controls {
        display: flex; align-items: center; justify-content: center;
        gap: 1.5rem; margin-top: 1.5rem; width: 100%;
      }
      .carousel-controls .carousel-arrow {
        position: static !important; transform: none !important;
      }
      .carousel-controls .carousel-dots {
        margin-top: 0; gap: 0.75rem;
      }
    `;
    document.head.appendChild(style);
  }

  const wrap = document.createElement("div");
  wrap.className = "carousel-wrap";

  container.parentNode.insertBefore(wrap, container);
  wrap.appendChild(container);
  container.classList.add("carousel-track");

  const controlsWrap = document.createElement("div");
  controlsWrap.className = "carousel-controls";

  const prevBtn = document.createElement("button");
  prevBtn.type = "button";
  prevBtn.className = "carousel-arrow carousel-arrow--prev";
  prevBtn.setAttribute("aria-label", "Scroll left");
  prevBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="15 18 9 12 15 6"/></svg>`;

  const dotsWrap = document.createElement("div");
  dotsWrap.className = "carousel-dots";

  const nextBtn = document.createElement("button");
  nextBtn.type = "button";
  nextBtn.className = "carousel-arrow carousel-arrow--next";
  nextBtn.setAttribute("aria-label", "Scroll right");
  nextBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="9 18 15 12 9 6"/></svg>`;

  controlsWrap.appendChild(prevBtn);
  controlsWrap.appendChild(dotsWrap);
  controlsWrap.appendChild(nextBtn);
  wrap.appendChild(controlsWrap);

  setupArrows(wrap);
}

function setupArrows(wrap) {
  const track = wrap.querySelector(".carousel-track");
  const prevBtn = wrap.querySelector(".carousel-arrow--prev");
  const nextBtn = wrap.querySelector(".carousel-arrow--next");
  if (!track || !prevBtn || !nextBtn) return;

  function scrollByCard(dir) {
    const card = track.querySelector(":scope > *");
    const gap = parseFloat(getComputedStyle(track).columnGap || getComputedStyle(track).gap || 24);
    const width = card ? card.getBoundingClientRect().width + gap : track.clientWidth * 0.8;
    track.scrollBy({ left: dir * width, behavior: "smooth" });
  }

  function updateArrowState() {
    const max = track.scrollWidth - track.clientWidth - 4;
    prevBtn.disabled = track.scrollLeft <= 4;
    nextBtn.disabled = track.scrollLeft >= max;
    
    const dotsWrap = wrap.querySelector(".carousel-dots");
    if (dotsWrap && track.scrollWidth > track.clientWidth) {
      // Calculate how many "pages" exist
      const gap = parseFloat(getComputedStyle(track).columnGap || 24);
      const card = track.querySelector(":scope > *");
      const cardWidth = card ? card.getBoundingClientRect().width + gap : 300;
      
      const numItems = track.children.length;
      if (dotsWrap.children.length !== numItems) {
        dotsWrap.innerHTML = Array(numItems).fill(0).map((_, i) => `<button class="carousel-dot" type="button"></button>`).join("");
        Array.from(dotsWrap.children).forEach((dot, i) => {
          dot.addEventListener("click", () => {
            track.scrollTo({ left: i * cardWidth, behavior: "smooth" });
          });
        });
      }
      
      const activeIndex = Math.min(Math.round(track.scrollLeft / cardWidth), numItems - 1);
      Array.from(dotsWrap.children).forEach((dot, i) => {
        dot.classList.toggle("active", i === activeIndex);
      });
    } else if (dotsWrap) {
      dotsWrap.innerHTML = "";
    }
  }

  prevBtn.addEventListener("click", () => scrollByCard(-1));
  nextBtn.addEventListener("click", () => scrollByCard(1));
  track.addEventListener("scroll", updateArrowState, { passive: true });
  window.addEventListener("resize", updateArrowState);

  // Re-check after content (e.g. async product fetch) settles
  setTimeout(updateArrowState, 300);
  updateArrowState();
}
