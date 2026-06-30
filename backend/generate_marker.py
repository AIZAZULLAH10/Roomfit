import cv2

# Select dictionary
dictionary = cv2.aruco.getPredefinedDictionary(
    cv2.aruco.DICT_4X4_50
)

# Generate marker with ID 23
marker = cv2.aruco.generateImageMarker(
    dictionary,
    23,
    600
)

cv2.imwrite("marker23.png", marker)

print("Marker generated successfully.")