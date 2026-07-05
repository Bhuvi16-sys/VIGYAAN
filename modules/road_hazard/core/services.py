"""
services.py

Road Hazard Detection Service
"""
import cv2
import os
import threading
import time
from datetime import datetime

from core.camera import Camera
from core.detector import HazardDetector
from core.risk_engine import RiskEngine
from core.schemas import DetectionResponse


class RoadHazardService:

    def __init__(self):

        # self.camera = Camera(source=0)

        self.detector = HazardDetector()

        self.risk_engine = RiskEngine()

        self.running = False

        self.thread = None

        self.lock = threading.Lock()

        self.latest_result = DetectionResponse(

            module="Road Hazard Detection",

            status="Waiting",

            timestamp="",

            processing_time_ms=0,

            hazard_count=0,

            hazards=[]

        )

    # =====================================================
    # Start Background Thread
    # =====================================================

    def start(self):

        if self.running:
            return

        self.running = True

        self.thread = threading.Thread(

            target=self._detection_loop,

            daemon=True

        )

        self.thread.start()

    # =====================================================

    def stop(self):

        self.running = False

        if self.thread:

            self.thread.join()

        # self.camera.release()

    # =====================================================
    # Background Detection
    # =====================================================

    def _detection_loop(self):

        image_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "data",
            "test_images",
            "pothole1.jpg"      # <-- use your image name
        )

        image = cv2.imread(image_path)

        if image is None:
            print("[ERROR] Could not load test image.")
            return

        while self.running:

            result = self.process_image(image)

            with self.lock:
                self.latest_result = result

            time.sleep(0.2)

    # =====================================================
    # Used by POST /detect
    # =====================================================

    def process_image(self, image):

        start = time.perf_counter()

        detections = self.detector.detect(image)

        hazards = self.risk_engine.process(detections)

        processing_time = round(

            (time.perf_counter() - start) * 1000,

            2

        )

        return DetectionResponse(

            module="Road Hazard Detection",

            status="success",

            timestamp=datetime.utcnow().isoformat() + "Z",

            processing_time_ms=processing_time,

            hazard_count=len(hazards),

            hazards=hazards

        )

    # =====================================================
    # Used by GET /detect
    # =====================================================

    def get_latest_result(self):

        with self.lock:

            return self.latest_result