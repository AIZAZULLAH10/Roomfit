from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.image_processor import ImageProcessor
from app.services.gemini_service import GeminiService

router = APIRouter(
    prefix="/api",
    tags=["Image Analysis"],
)

# ==========================================
# Directories
# ==========================================

UPLOAD_DIR = Path("app/uploads")
PROCESSED_DIR = Path("app/processed")

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

PROCESSED_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

# ==========================================
# Constants
# ==========================================

ALLOWED_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
}

MAX_SIZE = 10 * 1024 * 1024  # 10 MB

# ==========================================
# Upload Image
# ==========================================

@router.post("/upload-image")
async def upload_image(file: UploadFile = File(...)):

    # -----------------------------
    # Validate File Type
    # -----------------------------

    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, JPEG and PNG images are allowed.",
        )

    # -----------------------------
    # Read Uploaded File
    # -----------------------------

    content = await file.read()

    if len(content) > MAX_SIZE:
        raise HTTPException(
            status_code=400,
            detail="Image size must be less than 10 MB.",
        )

    # -----------------------------
    # Save Original Image
    # -----------------------------

    upload_path = UPLOAD_DIR / file.filename

    with open(upload_path, "wb") as buffer:
        buffer.write(content)

    processed_path = PROCESSED_DIR / file.filename

    # -----------------------------
    # OpenCV Processing
    # -----------------------------

    try:

        result = ImageProcessor.process(
            input_path=str(upload_path),
            output_path=str(processed_path),
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"OpenCV processing failed: {error}",
        )

    # -----------------------------
    # Gemini Analysis
    # -----------------------------

    try:

        gemini = GeminiService()

        analysis = gemini.analyze_room(
            result["processed_path"]
        )

    except Exception as error:

        analysis = {
            "room_type": "Unknown",
            "interior_style": "Unknown",
            "dominant_colors": [],
            "lighting": "Unknown",
            "objects": [],
            "empty_spaces": [],
            "recommendations": [],
            "error": str(error),
        }

    # -----------------------------
    # Success Response
    # -----------------------------

    return {

        "success": True,

        "message": "Image uploaded and analyzed successfully.",

        "filename": file.filename,

        # Frontend URLs
        "original_image": f"/uploads/{file.filename}",

        "processed_image": f"/processed/{file.filename}",

        # Marker Detection
        "markers_detected": result["marker"]["found"],

        "marker_count": result["marker"]["count"],

        "marker_ids": result["marker"]["ids"],

        # AI Analysis
        "analysis": analysis,

        "size": len(content),
    }