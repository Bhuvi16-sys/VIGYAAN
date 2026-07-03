"""
config.py

Central configuration for the Road Hazard Detection Service.
"""

from pathlib import Path

# ==========================================================
# PROJECT PATHS
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODEL_DIR = PROJECT_ROOT / "model"

DATA_DIR = PROJECT_ROOT / "data"

OUTPUT_DIR = DATA_DIR / "output"


# ==========================================================
# DETECTOR CONFIGURATION
# ==========================================================

class DetectorConfig:

    # COCO Model
    COCO_MODEL = MODEL_DIR / "yolov8n.pt"

    # Custom Road Damage Model
    ROAD_MODEL = MODEL_DIR / "best.pt"

    IMAGE_SIZE = 640

    CONFIDENCE_THRESHOLD = 0.35

    IOU_THRESHOLD = 0.45


# ==========================================================
# RISK ENGINE CONFIGURATION
# ==========================================================

class RiskConfig:

    SCALE_FACTOR = 1200

    SEVERITY_RULES = {

        "vehicle": {
            "critical": 8,
            "high": 15,
            "medium": 30
        },

        "pedestrian": {
            "critical": 5,
            "high": 10,
            "medium": 20
        },

        "animal": {
            "critical": 6,
            "high": 12,
            "medium": 25
        },

        "road_damage": {
            "critical": 4,
            "high": 8,
            "medium": 15
        }
    }


# ==========================================================
# CLASS MAPPING
# ==========================================================

CLASS_MAPPING = {

    # Vehicles

    "car": "vehicle",
    "truck": "vehicle",
    "bus": "vehicle",
    "motorcycle": "vehicle",
    "bicycle": "vehicle",

    # Human

    "person": "pedestrian",

    # Animals

    "dog": "animal",
    "cat": "animal",
    "cow": "animal",
    "horse": "animal",
    "sheep": "animal",
    "bird": "animal",

    # Road Damage

    "pothole": "road_damage",
    "longitudinal crack": "road_damage",
    "crocodile crack": "road_damage",
}