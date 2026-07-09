"""
Minimal Gemini Service for the 30% milestone.

Scope: ask Gemini for a brief plain-text description of the room.
Nothing more — no color extraction schema, no bounding boxes, no
product suggestions. This is deliberately thin so Gemini stays
secondary to the ArUco marker detection in the committee demo.

Skips silently if GEMINI_API_KEY is not configured — the rest of
the pipeline continues normally.
"""

import logging

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

_PROMPT = (
    "You are looking at a photo of a room or indoor space. "
    "In 2-3 sentences, describe only what you can see: "
    "the type of room, general style, and any notable furniture or features. "
    "Do not suggest products, make recommendations, or speculate beyond what is visible."
)


class GeminiService:
    """
    Single responsibility: send an image to Gemini and return a
    plain-text room description string. Nothing else.
    """

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def describe(self, image_path: str) -> str:
        """
        Returns a 2-3 sentence room description, or an empty string on failure.
        Callers should treat an empty string as 'not available' and continue.
        """
        try:
            image_bytes = open(image_path, "rb").read()
            ext = image_path.rsplit(".", 1)[-1].lower()
            mime_map = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
            mime_type = mime_map.get(ext, "image/jpeg")

            response = self._client.models.generate_content(
                model=self._model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    _PROMPT,
                ],
            )
            return (response.text or "").strip()
        except Exception as exc:
            logger.warning("Gemini describe() failed: %s", exc)
            return ""
