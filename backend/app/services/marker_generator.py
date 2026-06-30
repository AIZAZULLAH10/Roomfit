import cv2

from pathlib import Path


class MarkerGenerator:

    @staticmethod
    def generate(marker_id: int = 23):

        dictionary = cv2.aruco.getPredefinedDictionary(
            cv2.aruco.DICT_4X4_50
        )

        marker = cv2.aruco.generateImageMarker(
            dictionary,
            marker_id,
            600,
        )

        output_dir = Path("app/markers")
        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = output_dir / f"aruco_{marker_id}.png"

        cv2.imwrite(
            str(output_path),
            marker,
        )

        return str(output_path)