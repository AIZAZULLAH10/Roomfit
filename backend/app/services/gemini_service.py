import os
import json

from google import genai
from PIL import Image


class GeminiService:

    def __init__(self):

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables.")

        self.client = genai.Client(api_key=api_key)

    def analyze_room(self, image_path: str):

        image = Image.open(image_path)

        prompt = """
You are an AI interior designer.

Analyze this room image carefully.

Return ONLY valid JSON.

Do not include markdown.
Do not include explanations.
Do not include code blocks.

Return exactly this format:

{
    "room_type": "",
    "interior_style": "",
    "dominant_colors": [],
    "lighting": "",
    "objects": [],
    "empty_spaces": [],
    "recommendations": []
}

Rules:

- room_type should be one of:
Living Room
Bedroom
Dining Room
Kitchen
Office
Bathroom
Other

- interior_style should be one of:
Modern
Minimalist
Scandinavian
Industrial
Classic
Luxury
Contemporary
Traditional
Other

- dominant_colors should contain 3-5 colors.

- objects should contain every visible furniture item.

- empty_spaces should describe locations where furniture can be placed.

- recommendations should contain furniture that matches the room.
"""

        response = self.client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                prompt,
                image
            ]
        )

        text = response.text.strip()

        # Remove markdown if Gemini returns it

        text = text.replace("```json", "")
        text = text.replace("```", "")
        text = text.strip()

        try:
            return json.loads(text)

        except json.JSONDecodeError:

            return {
                "room_type": "",
                "interior_style": "",
                "dominant_colors": [],
                "lighting": "",
                "objects": [],
                "empty_spaces": [],
                "recommendations": [],
                "raw_response": text
            }