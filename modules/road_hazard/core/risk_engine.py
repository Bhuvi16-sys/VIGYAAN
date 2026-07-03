"""
risk_engine.py

Converts detections into normalized hazards.
"""

from typing import List

from core.config import CLASS_MAPPING, RiskConfig
from core.schemas import Detection, Hazard


class RiskEngine:

    def __init__(self):

        self.scale_factor = RiskConfig.SCALE_FACTOR
        self.rules = RiskConfig.SEVERITY_RULES

    # ---------------------------------------------------------

    def estimate_distance(self, bbox):

        """
        Approximate distance using bounding box height.
        """

        height = max(bbox.y2 - bbox.y1, 1)

        distance = self.scale_factor / height

        return round(distance, 2)

    # ---------------------------------------------------------

    def calculate_severity(
        self,
        hazard_type: str,
        distance: float
    ) -> str:

        thresholds = self.rules.get(

            hazard_type,

            {
                "critical": 5,
                "high": 10,
                "medium": 20,
            }

        )

        if distance <= thresholds["critical"]:
            return "Critical"

        elif distance <= thresholds["high"]:
            return "High"

        elif distance <= thresholds["medium"]:
            return "Medium"

        return "Low"

    # ---------------------------------------------------------

    def process(
        self,
        detections: List[Detection]
    ) -> List[Hazard]:

        hazards = []

        for detection in detections:

            raw_class = detection.class_name.lower()

            hazard_type = CLASS_MAPPING.get(
                raw_class,
                raw_class,
            )

            distance = self.estimate_distance(
                detection.bbox
            )

            # Ignore very distant hazards
            if distance > 50:
                continue

            severity = self.calculate_severity(
                hazard_type,
                distance,
            )

            hazards.append(

                Hazard(

                    type=hazard_type.replace(
                        "_",
                        " "
                    ).title(),

                    # Original YOLO class
                    sub_type=detection.class_name.title(),

                    confidence=round(
                        detection.confidence,
                        2
                    ),

                    distance=distance,

                    severity=severity,

                    bbox=detection.bbox,

                )

            )

        return hazards