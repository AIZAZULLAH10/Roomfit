/**
 * featureSlider.js — the About page's "How it works" slider.
 *
 * The slides are plain markup in the page (so they read as a list without
 * JavaScript); this adds navigation around them:
 *
 *   * native horizontal scroll with CSS scroll-snap, so touch swipe and
 *     trackpad gestures work without any gesture code
 *   * previous / next buttons (disabled at the ends — no wrap-around, so the
 *     slide count stays meaningful) and one dot per slide
 *   * arrow keys, Home and End while the track has focus
 *   * no autoplay: the slides carry text to read, and moving them on a timer
 *     would take control away from the reader
 *   * instant jumps instead of smooth scrolling for prefers-reduced-motion
 *
 * Markup expected: a root [data-feature-slider] containing
 * .fslider__track > .fslider__slide (any number).
 */

const reduceMotion = () =>
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export function initFeatureSlider(root) {
  if (!root || root.dataset.sliderReady) return null;
  const track = root.querySelector(".fslider__track");
  const slides = [...root.querySelectorAll(".fslider__slide")];
  if (!track || !slides.length) return null;
  root.dataset.sliderReady = "1";

  const n = slides.length;
  slides.forEach((slide, i) => {
    slide.setAttribute("role", "group");
    slide.setAttribute("aria-roledescription", "slide");
    slide.setAttribute("aria-label", `${i + 1} of ${n}`);
  });
  track.setAttribute("tabindex", "0");

  const controls = document.createElement("div");
  controls.className = "fslider__controls";
  controls.innerHTML = `
    <button type="button" class="fslider__arrow" data-dir="-1" aria-label="Previous slide">
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
    </button>
    <div class="fslider__dots">
      ${slides
        .map(
          (
            s,
            i,
          ) => `<button type="button" class="fslider__dot" data-index="${i}"
          aria-label="Go to slide ${i + 1}: ${escapeAttr(s.dataset.title || "")}"></button>`,
        )
        .join("")}
    </div>
    <p class="fslider__count" aria-hidden="true"><span>1</span> / ${n}</p>
    <button type="button" class="fslider__arrow" data-dir="1" aria-label="Next slide">
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>
    </button>`;
  root.appendChild(controls);

  const prev = controls.querySelector('[data-dir="-1"]');
  const next = controls.querySelector('[data-dir="1"]');
  const dots = [...controls.querySelectorAll(".fslider__dot")];
  const count = controls.querySelector(".fslider__count span");
  const live = document.createElement("p");
  live.className = "fslider__live";
  live.setAttribute("aria-live", "polite");
  root.appendChild(live);

  let current = -1;

  function goTo(index) {
    const i = Math.max(0, Math.min(n - 1, index));
    track.scrollTo({
      left: slides[i].offsetLeft - track.offsetLeft,
      behavior: reduceMotion() ? "auto" : "smooth",
    });
  }

  function setCurrent(i, announce) {
    if (i === current) return;
    current = i;
    dots.forEach((d, k) =>
      d.setAttribute("aria-current", k === i ? "true" : "false"),
    );
    prev.disabled = i === 0;
    next.disabled = i === n - 1;
    count.textContent = String(i + 1);
    if (announce)
      live.textContent = `Slide ${i + 1} of ${n}: ${slides[i].dataset.title || ""}`;
  }

  // The slide nearest the track's left edge is the current one. One frame
  // per scroll burst, not one update per scroll event.
  let frame = 0;
  track.addEventListener(
    "scroll",
    () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const w = track.clientWidth || 1;
        setCurrent(Math.round(track.scrollLeft / w), true);
      });
    },
    { passive: true },
  );

  prev.addEventListener("click", () => goTo(current - 1));
  next.addEventListener("click", () => goTo(current + 1));
  dots.forEach((d) =>
    d.addEventListener("click", () => goTo(Number(d.dataset.index))),
  );
  track.addEventListener("keydown", (e) => {
    const moves = {
      ArrowLeft: current - 1,
      ArrowRight: current + 1,
      Home: 0,
      End: n - 1,
    };
    if (!(e.key in moves)) return;
    e.preventDefault();
    goTo(moves[e.key]);
  });

  // A slide image that fails to load leaves its caption over a plain panel
  // instead of a broken-image icon.
  root.querySelectorAll(".fslider__media img").forEach((img) => {
    const fail = () =>
      img.closest(".fslider__media")?.classList.add("fslider__media--missing");
    if (img.complete && img.naturalWidth === 0) fail();
    img.addEventListener("error", fail, { once: true });
  });

  setCurrent(0, false);
  return {
    goTo,
    get current() {
      return current;
    },
  };
}

function escapeAttr(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;");
}
