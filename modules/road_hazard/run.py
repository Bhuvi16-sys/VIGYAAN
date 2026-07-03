"""
run.py

Main application for the VIGYAAN Road Hazard Detection Module.
"""

import time
import cv2

from core.camera import Camera
from core.detector import HazardDetector
from core.risk_engine import RiskEngine

from core.utils import (
    draw_banner,
    draw_hazards,
    draw_statistics,
    draw_fps,
    draw_footer,
)


class RoadHazardDetectionService:
    """
    Main service for real-time road hazard detection.
    """

    def __init__(self):

        print("=" * 70)
        print("VIGYAAN - Road Hazard Detection Service")
        print("=" * 70)

        self.camera = Camera(source=0)

        self.detector = HazardDetector()

        self.risk_engine = RiskEngine()

        print("[INFO] System initialized successfully.")
        print("=" * 70)

    # ---------------------------------------------------------

    def process_frame(self, frame):

        detections = self.detector.detect(frame)

        hazards = self.risk_engine.process(detections)

        return hazards

    # ---------------------------------------------------------

    def run(self):

        print("[INFO] Starting webcam...")
        print("[INFO] Press 'Q' to quit.")

        while True:

            start_time = time.time()

            ret, frame = self.camera.read()

            if not ret:
                print("[ERROR] Failed to read frame.")
                break

            # ------------------------------------
            # AI Pipeline
            # ------------------------------------

            hazards = self.process_frame(frame)

            # ------------------------------------
            # FPS
            # ------------------------------------

            fps = 1 / max(time.time() - start_time, 0.001)

            # ------------------------------------
            # Dashboard
            # ------------------------------------

            draw_banner(frame)

            draw_hazards(frame, hazards)

            draw_statistics(frame, hazards)

            draw_fps(frame, fps)

            draw_footer(frame)

            # ------------------------------------
            # Display
            # ------------------------------------

            cv2.imshow(
                "VIGYAAN - Road Hazard Detection",
                frame,
            )

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break

        self.shutdown()

    # ---------------------------------------------------------

    def shutdown(self):

        print("[INFO] Closing application...")

        self.camera.release()

        cv2.destroyAllWindows()

        print("[INFO] Shutdown complete.")


# ==========================================================
# Main
# ==========================================================

def main():

    try:

        service = RoadHazardDetectionService()

        service.run()

    except KeyboardInterrupt:

        print("\n[INFO] Interrupted by user.")

    except Exception as e:

        print(f"[ERROR] {e}")


if __name__ == "__main__":

    main()