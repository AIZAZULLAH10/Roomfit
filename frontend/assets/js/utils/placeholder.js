/**
 * The tile shown when a product image will not load.
 *
 * Three places needed a fallback and each pointed at a different catalog
 * photograph. Those photographs went when the catalog became 3D models, so
 * every fallback became a second broken image behind the first — and one of
 * them, `assets/images/placeholder.png`, had never existed at all.
 *
 * Drawn inline instead of fetched: a fallback that can itself 404 is not a
 * fallback. It also costs no request, which matters when a grid of them
 * appears at once.
 */

const SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400">
  <rect width="400" height="400" fill="#f2efea"/>
  <path d="M150 230h100v60H150z M165 200h70v30h-70z" fill="#e0d9cf"/>
  <text x="200" y="330" text-anchor="middle" font-family="system-ui,sans-serif"
        font-size="16" fill="#a89e91">Image unavailable</text>
</svg>`;

export const PLACEHOLDER_IMG =
  "data:image/svg+xml;charset=utf-8," + encodeURIComponent(SVG);
