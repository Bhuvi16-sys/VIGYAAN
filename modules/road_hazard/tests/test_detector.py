import cv2

from core.detector import HazardDetector

detector = HazardDetector()

image = cv2.imread("data/test_images/pothole1.jpg")

detections = detector.detect(image)

for d in detections:
    print(d)