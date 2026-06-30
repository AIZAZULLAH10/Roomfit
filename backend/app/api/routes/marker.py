from fastapi import APIRouter

from app.services.marker_generator import MarkerGenerator

router = APIRouter(
    prefix="/api",
    tags=["Marker"],
)


@router.get("/generate-marker/{marker_id}")
def generate_marker(marker_id: int):

    path = MarkerGenerator.generate(marker_id)

    return {
        "success": True,
        "marker_id": marker_id,
        "path": path,
    }