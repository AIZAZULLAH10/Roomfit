import cv2

from pathlib import Path

from app.services.marker_detector import MarkerDetector


class ImageProcessor:

    marker_detector = MarkerDetector()

    @classmethod
    def process(cls, input_path: str, output_path: str):

        image = cv2.imread(input_path)

        if image is None:
            raise ValueError("Unable to read image.")

        # =====================================
        # Resize (Keep Aspect Ratio)
        # =====================================

        height, width = image.shape[:2]

        MAX_WIDTH = 1280

        if width > MAX_WIDTH:

            ratio = MAX_WIDTH / width

            image = cv2.resize(
                image,
                (
                    int(width * ratio),
                    int(height * ratio),
                ),
            )

        # =====================================
        # Noise Reduction
        # =====================================

        image = cv2.GaussianBlur(
            image,
            (3, 3),
            0,
        )

        # =====================================
        # Brightness & Contrast
        # =====================================

        image = cv2.convertScaleAbs(
            image,
            alpha=1.15,
            beta=12,
        )

        # =====================================
        # Marker Detection
        # =====================================

        image, marker_result = cls.marker_detector.detect_marker(
            image
        )

        # =====================================
        # Save Processed Image
        # =====================================

        Path(output_path).parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        cv2.imwrite(
            output_path,
            image,
        )

        return {
            "processed_path": output_path,
            "marker": marker_result,
        }