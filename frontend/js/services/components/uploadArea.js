export function createUploadArea() {
  return `

    <div id="drop-zone" class="upload-card">

        <div class="upload-icon">

            <i data-lucide="upload-cloud"></i>

        </div>

        <h2>Upload Room Image</h2>

        <p>

            Drag & Drop your room image here

        </p>

        <span class="divider">

            OR

        </span>

        <label class="upload-btn">

            Browse Image

            <input
                id="room-image"
                type="file"
                accept=".jpg,.jpeg,.png"
                hidden>

        </label>

        <div class="upload-info">

            <small>Supported: JPG • JPEG • PNG</small>

            <small>Maximum Size: 10 MB</small>

        </div>

    </div>

    `;
}
