/**
 * SmartRoomMatch brand mark.
 *
 * What it means
 * ─────────────
 * Two layers, because the product is two things happening at once.
 *
 *   The four corner brackets are the scan. They are the universal sign for
 *   a camera framing something, and here they are the AI looking at your
 *   room — the same brackets the scanner draws around what it detects.
 *
 *   The sofa inside them is what the room gets back: a real piece of
 *   furniture, placed where it fits.
 *
 * The two are deliberately drawn in different colours. Brass is what the
 * software contributes — the framing, the measuring, the recommendation.
 * Solid ink or bone is the real object in the real room. The gap between
 * the brackets and the sofa is the free floor the backend actually measures,
 * so even the empty space in the mark means something.
 *
 * Read in one line: *we look at your room, and put the right thing in it.*
 *
 * Why it should stick: it is one silhouette, symmetrical, and legible at
 * 20px. There is no lettering inside it to fall apart when it shrinks, and
 * nothing in it is specific to a colour scheme — the furniture takes
 * `currentColor`, so it inverts with the theme for free.
 *
 * Rendered inline rather than as an <img> so it inherits the theme and
 * costs no extra request.
 */

/** The mark on its own. `size` is the square edge in px. */
export function logoMark(size = 30) {
  return `
    <svg class="brandmark__glyph" width="${size}" height="${size}" viewBox="0 0 32 32"
         fill="none" role="img" aria-label="SmartRoomMatch" focusable="false">
      <!-- The scan: four brackets framing the room. -->
      <g class="brandmark__scan" stroke="currentColor" stroke-width="2.4"
         stroke-linecap="round" stroke-linejoin="round">
        <path d="M3.2 10.6V5.9A2.7 2.7 0 0 1 5.9 3.2h4.7"/>
        <path d="M21.4 3.2h4.7a2.7 2.7 0 0 1 2.7 2.7v4.7"/>
        <path d="M28.8 21.4v4.7a2.7 2.7 0 0 1-2.7 2.7h-4.7"/>
        <path d="M10.6 28.8H5.9a2.7 2.7 0 0 1-2.7-2.7v-4.7"/>
      </g>
      <!-- The match: the piece that belongs there. -->
      <g class="brandmark__piece" fill="currentColor">
        <rect x="10.4" y="11.5" width="11.2" height="5.9" rx="2.2"/>
        <rect x="7.4" y="16.1" width="17.2" height="5.5" rx="2.3"/>
      </g>
      <g class="brandmark__piece" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
        <path d="M10.2 21.8v2.1M21.8 21.8v2.1"/>
      </g>
    </svg>`;
}

/**
 * Mark plus wordmark, as one link.
 *
 * The name stays alongside the mark. A mark nobody has seen before carries
 * no meaning on its own yet, and the wordmark is what teaches it; brands
 * drop the words only once the shape is already known.
 */
export function logoLockup(href, { size = 30, className = "" } = {}) {
  return `
    <a href="${href}" class="brandmark ${className}" aria-label="SmartRoomMatch — home">
      ${logoMark(size)}
      <span class="brandmark__word"><span class="logo-accent">Smart</span>RoomMatch</span>
    </a>`;
}
