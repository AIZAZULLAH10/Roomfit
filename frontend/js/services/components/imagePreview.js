export function createImagePreview() {
  return `

    <div class="preview-card">

        <img
            id="preview-image"
            class="preview-image hidden"
            alt="Room Preview">

        <div
            id="preview-placeholder"
            class="preview-placeholder">

            <i data-lucide="image"></i>

            <h3>No Image Selected</h3>

            <p>

                Upload a room image to preview it here.

            </p>

        </div>

    </div>

    `;
}
