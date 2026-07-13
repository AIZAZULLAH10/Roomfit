# SmartRoomMatch API Reference

This document details the RESTful APIs exposed by the FastAPI backend to communicate with the frontend.

## 1. Static Catalog APIs
These APIs serve the furniture product catalog.

*   `GET /` & `GET /health`
    *   **Purpose**: Health checks to verify the server is running.
    *   **Response**: `{"status": "ok"}`
*   `GET /api/products`
    *   **Purpose**: Retrieves the full list of products. Accepts an optional `?category=` query parameter to filter results.
*   `GET /api/products/categories`
    *   **Purpose**: Returns a list of available product categories (e.g., Bedroom, Living Room).
*   `GET /api/products/{id}`
    *   **Purpose**: Fetches a single product's details by its ID.

## 2. The Core AI Pipeline API

### `POST /api/upload`
This is the primary endpoint of the application. It receives an image, processes it through the AI pipeline, and returns structural data and an annotated image.

**Request:** `multipart/form-data`, requiring a `file` field containing a JPEG, PNG, or WEBP image.

**Response Schema:**
```json
{
  "upload_id": "unique-uuid",
  "filename": "room.jpg",
  "original_image_url": "/uploads/uuid_original.jpg",
  "processed_image_url": "/processed/uuid_processed.jpg",
  "markers": { "found": true, "count": 1, "ids": [23] },
  "scene_analysis": {
    "step1": { "objects": [ ... ] },
    "step2": { "blocked_zones": [ ... ], "placeable_zones": [ ... ] },
    "step3": { "items": [ ... ] },
    "items": [ 
      { "type": "furniture", "box": [100, 200, 400, 300], "label": "sofa", "color_hex": "#8E24AA" }
    ],
    "timings": { "step1_hf_seconds": 6.9, "step2_groq_seconds": 1.8, "step3_gemini_seconds": 2.4, "total_seconds": 11.1 }
  }
}
```

**Key Data Points:**
*   `processed_image_url`: The URL to the new image with bounding boxes drawn over it.
*   `scene_analysis.items`: The final, authoritative list of detected objects (walls, windows, furniture, empty space). This is what the frontend uses to display AI results.
*   `timings`: Shows exactly how long each AI model took to process the request.

## 3. Static File Serving
*   `GET /uploads/{filename}`: Serves the original uploaded images.
*   `GET /processed/{filename}`: Serves the images that have been annotated by OpenCV.
