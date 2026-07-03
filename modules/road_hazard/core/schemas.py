"""
schemas.py

Pydantic data models for the Road Hazard Detection Service.
"""

from pydantic import BaseModel
from typing import List


# ==========================================================
# Bounding Box
# ==========================================================

class BoundingBox(BaseModel):

    x1: int
    y1: int
    x2: int
    y2: int


# ==========================================================
# Raw Detection (YOLO Output)
# ==========================================================

class Detection(BaseModel):

    class_name: str

    confidence: float

    bbox: BoundingBox


# ==========================================================
# Processed Hazard
# ==========================================================

class Hazard(BaseModel):

    # General Category
    type: str

    # Original YOLO Class
    sub_type: str

    confidence: float

    distance: float

    severity: str

    bbox: BoundingBox


# ==========================================================
# API Response
# ==========================================================

class DetectionResponse(BaseModel):

    module: str

    status: str

    timestamp: str

    processing_time_ms: float

    hazard_count: int

    hazards: List[Hazard]