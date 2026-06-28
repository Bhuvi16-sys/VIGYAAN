"""
VIGYAAN — Fatigue Detector (Bhuvi's Domain)
Specialized class for eye closure, blink, and yawn tracking.
"""

import time
import numpy as np
from collections import deque

# Constants
EAR_THRESHOLD     = 0.21
EAR_CONSEC_FRAMES = 3
MICROSLEEP_SEC    = 2.0
BLINK_WINDOW_SEC  = 60
YAWN_WINDOW_SEC   = 60
MAR_THRESHOLD     = 0.65

# MediaPipe Indices
LEFT_EYE    = [362, 385, 387, 263, 373, 380]
RIGHT_EYE   = [33,  160, 158, 133, 153, 144]
MOUTH_OUTER = [61, 291, 81, 178, 13, 402, 311, 308]


def _eye_aspect_ratio(landmarks, eye_indices, img_w, img_h):
    pts = np.array([
        [landmarks[i].x * img_w, landmarks[i].y * img_h]
        for i in eye_indices
    ])
    A = np.linalg.norm(pts[1] - pts[5])
    B = np.linalg.norm(pts[2] - pts[4])
    C = np.linalg.norm(pts[0] - pts[3])
    return (A + B) / (2.0 * C + 1e-6)


def _mouth_aspect_ratio(landmarks, img_w, img_h):
    pts = np.array([
        [landmarks[i].x * img_w, landmarks[i].y * img_h]
        for i in MOUTH_OUTER
    ])
    height = (np.linalg.norm(pts[2] - pts[6]) + np.linalg.norm(pts[3] - pts[7])) / 2
    width  = np.linalg.norm(pts[0] - pts[1])
    return height / (width + 1e-6)


class FatigueDetector:
    def __init__(self, alpha=0.3):
        self._alpha = alpha
        self.reset()

    def reset(self):
        self._consec_closed = 0
        self._closure_start = None
        self._closure_sec   = 0.0
        self._blink_times   = deque()
        self._yawn_times    = deque()
        self._in_yawn       = False
        self._ema_fatigue   = 0.0

    def process(self, landmarks, img_w, img_h):
        now = time.time()

        # 1. Calculate EAR
        left_ear  = _eye_aspect_ratio(landmarks, LEFT_EYE, img_w, img_h)
        right_ear = _eye_aspect_ratio(landmarks, RIGHT_EYE, img_w, img_h)
        ear       = (left_ear + right_ear) / 2.0

        # Eye closure duration & blinks
        if ear < EAR_THRESHOLD:
            self._consec_closed += 1
            if self._closure_start is None:
                self._closure_start = now
            self._closure_sec = now - self._closure_start
        else:
            if self._consec_closed >= EAR_CONSEC_FRAMES:
                self._blink_times.append(now)
            self._consec_closed = 0
            self._closure_start = None
            self._closure_sec   = 0.0

        # Prune old blinks
        while self._blink_times and now - self._blink_times[0] > BLINK_WINDOW_SEC:
            self._blink_times.popleft()
        blink_rate = int(len(self._blink_times) * (60 / BLINK_WINDOW_SEC))

        # 2. Mouth Aspect Ratio & Yawns
        mar = _mouth_aspect_ratio(landmarks, img_w, img_h)
        yawn_detected = mar > MAR_THRESHOLD
        if yawn_detected and not self._in_yawn:
            self._yawn_times.append(now)
            self._in_yawn = True
        elif not yawn_detected:
            self._in_yawn = False

        # Prune old yawns
        while self._yawn_times and now - self._yawn_times[0] > YAWN_WINDOW_SEC:
            self._yawn_times.popleft()
        yawn_count = len(self._yawn_times)

        # 3. Calculate Score
        # EAR component (40%)
        ear_norm = max(0.0, min(1.0, (EAR_THRESHOLD - ear) / EAR_THRESHOLD))
        ear_score = ear_norm * 40

        # Closure duration component (25%)
        closure_score = min(25.0, (self._closure_sec / MICROSLEEP_SEC) * 25)

        # Blink rate component (20%) — high or low dev from normal (15 bpm)
        normal_blink = 15
        blink_dev = abs(blink_rate - normal_blink)
        blink_score = min(20.0, (blink_dev / 15) * 20)

        # Yawn component (15%)
        yawn_score = min(15.0, (yawn_count / 3) * 15)

        raw_fatigue = ear_score + closure_score + blink_score + yawn_score
        self._ema_fatigue = self._alpha * raw_fatigue + (1 - self._alpha) * self._ema_fatigue

        return {
            "fatigue_score": int(round(self._ema_fatigue)),
            "raw_signals": {
                "ear": round(float(ear), 3),
                "eye_closure_duration_sec": round(float(self._closure_sec), 2),
                "blink_rate_per_min": int(blink_rate),
                "yawn_detected": bool(yawn_detected),
                "yawn_count_last_60s": int(yawn_count),
            }
        }
