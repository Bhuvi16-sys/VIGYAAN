"""
utils.py

Visualization utilities for VIGYAAN Road Hazard Detection
"""

import cv2
from typing import List

from core.schemas import Hazard

# ==========================================================
# Colors
# ==========================================================

COLORS = {
    "Critical": (0, 0, 255),       # Red
    "High": (0, 165, 255),         # Orange
    "Medium": (0, 255, 255),       # Yellow
    "Low": (0, 255, 0),            # Green
}

WHITE = (255, 255, 255)
BLACK = (35, 35, 35)
BLUE = (255, 180, 0)

# ==========================================================
# Banner
# ==========================================================

def draw_banner(frame):

    h, w = frame.shape[:2]

    cv2.rectangle(frame, (0, 0), (w, 65), BLACK, -1)

    cv2.putText(
        frame,
        "VIGYAAN",
        (20, 28),
        cv2.FONT_HERSHEY_DUPLEX,
        0.9,
        WHITE,
        2,
    )

    cv2.putText(
        frame,
        "Road Hazard Detection Service",
        (20, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (200, 200, 200),
        1,
    )

# ==========================================================
# Hazards
# ==========================================================

def draw_hazards(frame, hazards: List[Hazard]):

    for hazard in hazards:

        color = COLORS.get(hazard.severity, WHITE)

        x1 = hazard.bbox.x1
        y1 = hazard.bbox.y1
        x2 = hazard.bbox.x2
        y2 = hazard.bbox.y2

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            color,
            2,
        )

        label = (
            f"{hazard.type}"
            f" ({hazard.sub_type})"
            f" | {hazard.confidence:.2f}"
            f" | {hazard.distance:.1f}m"
            f" | {hazard.severity}"
        )

        (tw, th), _ = cv2.getTextSize(
            label,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            2,
        )

        cv2.rectangle(
            frame,
            (x1, y1 - 28),
            (x1 + tw + 10, y1),
            color,
            -1,
        )

        cv2.putText(
            frame,
            label,
            (x1 + 5, y1 - 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            WHITE,
            2,
        )

# ==========================================================
# FPS
# ==========================================================

def draw_fps(frame, fps):

    cv2.putText(
        frame,
        f"FPS : {fps:.1f}",
        (20, 95),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        BLUE,
        2,
    )

# ==========================================================
# Statistics
# ==========================================================

def draw_statistics(frame, hazards: List[Hazard]):

    vehicle = pedestrian = road = 0
    critical = high = medium = low = 0

    for hazard in hazards:

        if hazard.type == "Vehicle":
            vehicle += 1

        elif hazard.type == "Pedestrian":
            pedestrian += 1

        elif hazard.type == "Road Damage":
            road += 1

        if hazard.severity == "Critical":
            critical += 1

        elif hazard.severity == "High":
            high += 1

        elif hazard.severity == "Medium":
            medium += 1

        else:
            low += 1

    h, w = frame.shape[:2]

    panel_x = w - 280

    cv2.rectangle(
        frame,
        (panel_x, 70),
        (w - 10, 290),
        BLACK,
        -1,
    )

    cv2.rectangle(
        frame,
        (panel_x, 70),
        (w - 10, 290),
        BLUE,
        2,
    )

    cv2.putText(
        frame,
        "SYSTEM STATUS",
        (panel_x + 15, 100),
        cv2.FONT_HERSHEY_DUPLEX,
        0.65,
        WHITE,
        2,
    )

    info = [
        f"Vehicles     : {vehicle}",
        f"Pedestrians  : {pedestrian}",
        f"Road Damage  : {road}",
        "",
        f"Critical     : {critical}",
        f"High         : {high}",
        f"Medium       : {medium}",
        f"Low          : {low}",
    ]

    y = 135

    for line in info:

        cv2.putText(
            frame,
            line,
            (panel_x + 15, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            WHITE,
            1,
        )

        y += 24

# ==========================================================
# Footer
# ==========================================================

def draw_footer(frame):

    h, w = frame.shape[:2]

    cv2.rectangle(
        frame,
        (0, h - 30),
        (w, h),
        BLACK,
        -1,
    )

    cv2.putText(
        frame,
        "Press Q to Exit",
        (15, h - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        WHITE,
        1,
    )

    cv2.putText(
        frame,
        "Dual YOLO Edge AI",
        (w - 180, h - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        WHITE,
        1,
    )