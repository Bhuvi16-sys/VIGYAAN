"""
detector.py

Dual YOLO Detector

Model 1:
    COCO YOLOv8
    - Vehicles
    - Pedestrians
    - Animals

Model 2:
    Custom Road Damage Model
    - Potholes
    - Road Cracks

Returns:
    List[Detection]
"""

from typing import List

import numpy as np
from ultralytics import YOLO

from core.config import DetectorConfig
from core.schemas import BoundingBox, Detection


# ==========================================================
# Relevant COCO Classes
# ==========================================================

ALLOWED_COCO_CLASSES = {
    "person",
    "car",
    "truck",
    "bus",
    "motorcycle",
    "bicycle",
    "dog",
    "cat",
    "cow",
    "horse",
    "sheep",
    "bird",
}


class HazardDetector:

    def __init__(self):

        self.confidence = DetectorConfig.CONFIDENCE_THRESHOLD

        print("=" * 60)
        print("Loading Detection Models")
        print("=" * 60)

        # -----------------------------
        # COCO MODEL
        # -----------------------------

        print("[INFO] Loading COCO Model...")

        self.coco_model = YOLO(
            str(DetectorConfig.COCO_MODEL)
        )

        print("[INFO] COCO Model Loaded")

        # -----------------------------
        # ROAD DAMAGE MODEL
        # -----------------------------

        if not DetectorConfig.ROAD_MODEL.exists():

            raise FileNotFoundError(
                f"Road model not found: {DetectorConfig.ROAD_MODEL}"
            )

        print("[INFO] Loading Road Damage Model...")

        self.road_model = YOLO(
            str(DetectorConfig.ROAD_MODEL)
        )

        print("[INFO] Road Damage Model Loaded")

        print("=" * 60)

    # ==========================================================
    # PRIVATE
    # ==========================================================

    def _run_model(
        self,
        model: YOLO,
        frame: np.ndarray,
        allowed_classes=None
    ) -> List[Detection]:

        detections = []

        results = model.predict(
            source=frame,
            imgsz=DetectorConfig.IMAGE_SIZE,
            conf=self.confidence,
            iou=DetectorConfig.IOU_THRESHOLD,
            verbose=False,
        )

        for result in results:

            if result.boxes is None:
                continue

            for box in result.boxes:

                confidence = float(box.conf[0])

                if confidence < self.confidence:
                    continue

                class_id = int(box.cls[0])

                class_name = model.names[class_id]

                # Filter COCO classes
                if (
                    allowed_classes is not None
                    and class_name not in allowed_classes
                ):
                    continue

                x1, y1, x2, y2 = map(
                    int,
                    box.xyxy[0].tolist()
                )

                detections.append(

                    Detection(

                        class_name=class_name,

                        confidence=confidence,

                        bbox=BoundingBox(
                            x1=x1,
                            y1=y1,
                            x2=x2,
                            y2=y2,
                        )

                    )

                )

        return detections

    # ==========================================================
    # COCO
    # ==========================================================

    def detect_coco(
        self,
        frame: np.ndarray
    ) -> List[Detection]:

        return self._run_model(
            self.coco_model,
            frame,
            ALLOWED_COCO_CLASSES,
        )

    # ==========================================================
    # ROAD DAMAGE
    # ==========================================================

    def detect_road_damage(
        self,
        frame: np.ndarray
    ) -> List[Detection]:

        return self._run_model(
            self.road_model,
            frame,
        )

    # ==========================================================
    # MAIN
    # ==========================================================

    def detect(
        self,
        frame: np.ndarray
    ) -> List[Detection]:

        detections = []

        detections.extend(
            self.detect_coco(frame)
        )

        detections.extend(
            self.detect_road_damage(frame)
        )

        return detections