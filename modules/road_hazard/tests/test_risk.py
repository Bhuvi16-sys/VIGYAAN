from core.detector import HazardDetector
from core.risk_engine import RiskEngine
import cv2

detector = HazardDetector()
risk = RiskEngine()

image = cv2.imread("data/test_images/pothole1.jpg")

detections = detector.detect(image)

hazards = risk.process(detections)

for h in hazards:
    print(h)