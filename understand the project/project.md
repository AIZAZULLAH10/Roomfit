# SmartRoomMatch Project Flow

## The Core Objective
SmartRoomMatch solves the problem of buying furniture that doesn't fit a room. By using a combination of Computer Vision and Large Language Models, it analyzes a user's uploaded room photo, understands the spatial layout, and (in future phases) recommends furniture from a catalog that physically and aesthetically fits the space.

## Step-by-Step Project Flow

### 1. User Interaction (Frontend)
*   The user visits the website and navigates to the **AI Scanner** page.
*   They drag and drop or select a photo of their room.
*   The frontend uses `uploadApi.js` to send this image as `multipart/form-data` to the backend.

### 2. Validation & Preprocessing (Backend)
*   `ImageValidator` checks if the file is a valid image (JPEG/PNG/WEBP), under 10MB, and not corrupt.
*   The original image is saved to disk.
*   OpenCV resizes the image (max width 1280px) to optimize processing speed without losing vital details.

### 3. ArUco Marker Detection (Backend)
*   The `ArucoDetector` scans the image for ArUco markers. If found, these are used as physical scale references to eventually calculate real-world dimensions (e.g., this marker is exactly 10x10cm, so the wall must be 3 meters long).

### 4. The Sequential AI Pipeline (Backend)
The backend uses a 3-step "relay" pipeline, where each model passes its findings to the next:
*   **Step 1 (Hugging Face Vision Model):** Looks at the image and detects raw entities (doors, windows, existing furniture). It outputs a JSON of bounding boxes.
*   **Step 2 (Groq Text Model - LLaMA):** This model has no vision. It takes the JSON from Step 1 and uses pure spatial reasoning to figure out where furniture CAN be placed (`placeable_zones`) and where it CANNOT be placed (`blocked_zones`).
*   **Step 3 (Google Gemini):** Looks at the original image AND the JSON from Steps 1 & 2. It acts as an overseer, correcting any bad bounding boxes or mislabeled items, outputting the final perfected list.

### 5. Finalizing & Rendering (Backend)
*   `overlay_renderer.py` uses OpenCV to draw colored boxes over the image based on the final data from Gemini.
*   The processed image is saved to disk.
*   The FastAPI server returns a large JSON response containing the URLs to the images and the raw data of what was found.

### 6. Displaying Results (Frontend)
*   The frontend receives the JSON.
*   It updates the UI to show the processed image with bounding boxes.
*   It populates a list below the image showing exactly what the AI found (e.g., "1 Window detected", "1 Placeable Space detected").
