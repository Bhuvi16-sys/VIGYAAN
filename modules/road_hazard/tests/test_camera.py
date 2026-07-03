import cv2
import time

from core.detector import HazardDetector
from core.risk_engine import RiskEngine


# -----------------------------------------
# Initialize
# -----------------------------------------

detector = HazardDetector()

risk_engine = RiskEngine()

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    raise RuntimeError("Cannot open webcam")

print("Press Q to Quit")


# -----------------------------------------
# Main Loop
# -----------------------------------------

while True:

    start = time.time()

    ret, frame = cap.read()

    if not ret:
        break

    # ----------------------------
    # Detection
    # ----------------------------

    detections = detector.detect(frame)

    hazards = risk_engine.process(detections)

    # ----------------------------
    # Draw Hazards
    # ----------------------------

    for hazard in hazards:

        x1 = hazard.bbox.x1
        y1 = hazard.bbox.y1
        x2 = hazard.bbox.x2
        y2 = hazard.bbox.y2

        # Bounding Box

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0,255,0),
            2
        )

        label = (
            f"{hazard.type} | "
            f"{hazard.confidence:.2f} | "
            f"{hazard.distance:.1f}m | "
            f"{hazard.severity}"
        )

        cv2.putText(

            frame,

            label,

            (x1, y1-10),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.5,

            (0,255,0),

            2

        )

    # ----------------------------
    # FPS
    # ----------------------------

    fps = 1/(time.time()-start)

    cv2.putText(

        frame,

        f"FPS : {fps:.1f}",

        (20,30),

        cv2.FONT_HERSHEY_SIMPLEX,

        0.8,

        (0,0,255),

        2

    )

    cv2.imshow(

        "VIGYAAN - Road Hazard Detection",

        frame

    )

    key = cv2.waitKey(1)

    if key == ord("q"):
        break


cap.release()

cv2.destroyAllWindows()