import cv2


class MarkerDetector:

    def detect_marker(self, image):

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        dictionary = cv2.aruco.getPredefinedDictionary(
            cv2.aruco.DICT_4X4_50
        )

        parameters = cv2.aruco.DetectorParameters()

        detector = cv2.aruco.ArucoDetector(
            dictionary,
            parameters
        )

        corners, ids, _ = detector.detectMarkers(gray)

        result = {
            "found": False,
            "count": 0,
            "ids": []
        }

        if ids is not None:

            cv2.aruco.drawDetectedMarkers(
                image,
                corners,
                ids
            )

            result["found"] = True
            result["count"] = len(ids)
            result["ids"] = ids.flatten().tolist()

        return image, result