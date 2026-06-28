"""
VIGYAAN — Distraction Detector (Vaibhav's Domain)
Head pose estimation + YOLOv8n phone detection.

"""

import cv2
import math
import numpy as np

# TUNING ZONE                           
YAW_THRESHOLD    = 28.0  
PITCH_THRESHOLD  = 25.0  

ALERT_SCORE      = 55    #score that triggers red border + alarm
                         
EMA_ALPHA        = 0.12  

PHONE_CONF_THRES = 0.42  #YOLO confidence for phone  
YOLO_SKIP_FRAMES = 3     #YOLO every N frames   

MODEL_POINTS = np.array([
    (0.0,    0.0,    0.0),
    (0.0,   -330.0, -65.0),
    (-225.0,  170.0, -135.0),
    (225.0,   170.0, -135.0),
    (-150.0, -150.0, -125.0),
    (150.0,  -150.0, -125.0),
], dtype=np.float64)

POSE_LANDMARK_IDS = [1, 152, 263, 33, 287, 57]
PHONE_CLASS_ID    = 67  # COCO cell phone


def _head_pose(landmarks, img_w, img_h):
    image_points = np.array([
        [landmarks[i].x * img_w, landmarks[i].y * img_h]
        for i in POSE_LANDMARK_IDS
    ], dtype=np.float64)

    cam_matrix = np.array([
        [img_w, 0,         img_w / 2],
        [0,     img_w,     img_h / 2],
        [0,     0,         1        ]
    ], dtype=np.float64)

    success, rvec, _ = cv2.solvePnP(
        MODEL_POINTS, image_points, cam_matrix,
        np.zeros((4, 1)), flags=cv2.SOLVEPNP_ITERATIVE
    )
    if not success:
        return 0.0, 0.0, 0.0

    rmat, _ = cv2.Rodrigues(rvec)
    sy = math.sqrt(rmat[0, 0] ** 2 + rmat[1, 0] ** 2)
    if sy > 1e-6:
        pitch = math.degrees(math.atan2(-rmat[2, 0], sy))
        yaw   = math.degrees(math.atan2(rmat[2, 1], rmat[2, 2]))
    else:
        pitch = math.degrees(math.atan2(-rmat[2, 0], sy))
        yaw   = 0.0
    return float(pitch), float(yaw), 0.0  


def _distraction_score(yaw, pitch, phone_detected, phone_conf):
    """
    Score formula:
      - Below threshold:   0  → 25   (gentle pre-warning build-up)
      - At threshold:      35         (just crossed, not alerting yet)
      - 1.5× threshold:    57         (clear look-away, triggers alert)
      - 2× threshold:      72         (extreme turn)
      - Phone detected:    90–95
    """
    if phone_detected:
        return 90.0 + phone_conf * 5.0   # 90–95

    yaw_ratio   = abs(yaw)   / YAW_THRESHOLD    
    pitch_ratio = abs(pitch) / PITCH_THRESHOLD
    deviation   = max(yaw_ratio, pitch_ratio)   

    if deviation >= 1.0:
        return min(78.0, 35.0 + (deviation - 1.0) * 37.0)
    else:
        return deviation * 25.0


class DistractionDetector:
    def __init__(self):
        self._ema  = 0.0
        self._fc   = 0
        self._last_phone      = False
        self._last_phone_conf = 0.0
        self.simulated_phone_use = False

        try:
            from ultralytics import YOLO
            self._yolo = YOLO("yolov8n.pt")
            print("[DistractionDetector] YOLOv8n loaded.")
        except Exception as e:
            print(f"[DistractionDetector] YOLO unavailable: {e}")
            self._yolo = None

    def reset(self):
        self._ema = 0.0
        self.simulated_phone_use = False

    def _detect_phone(self, bgr_frame):
        if self._yolo is None:
            return False, 0.0
        results = self._yolo(bgr_frame, verbose=False,
                             conf=PHONE_CONF_THRES,
                             classes=[PHONE_CLASS_ID])
        best = 0.0
        for r in results:
            for box in r.boxes:
                best = max(best, float(box.conf[0]))
        return best > 0, round(best, 3)

    def process(self, face_landmarks, bgr_frame, img_w, img_h):
        self._fc += 1

        #Head pose 
        try:
            pitch, yaw, _ = _head_pose(face_landmarks, img_w, img_h)
        except Exception:
            pitch, yaw = 0.0, 0.0

        looking_away = (
            abs(yaw)   > YAW_THRESHOLD or
            abs(pitch) > PITCH_THRESHOLD
        )

        # Phone detection 
        if self._fc % YOLO_SKIP_FRAMES == 0:
            self._last_phone, self._last_phone_conf = self._detect_phone(bgr_frame)

        phone = self._last_phone or self.simulated_phone_use
        phone_conf = 1.0 if self.simulated_phone_use else self._last_phone_conf

        #Score 
        raw = _distraction_score(yaw, pitch, phone, phone_conf)
        self._ema = EMA_ALPHA * raw + (1 - EMA_ALPHA) * self._ema
        score = int(round(self._ema))

        #Category 
        if phone:
            category = "phone_use"
        elif looking_away:
            category = "looking_away"
        else:
            category = "normal"

        #Confidence 
        if phone:
            confidence = phone_conf if phone_conf > 0 else 0.95
        elif looking_away:
            dev = max(abs(yaw) / YAW_THRESHOLD, abs(pitch) / PITCH_THRESHOLD)
            confidence = round(min(1.0, dev - 1.0 + 0.6), 2)
        else:
            confidence = 0.95

        return {
            "distraction_score": score,
            "behavior_category": category,
            "confidence_score":  round(confidence, 2),
            #ALERT_SCORE exported for dashboard 
            "alert_threshold":   ALERT_SCORE,
            "raw_signals": {
                "looking_away":       bool(looking_away),
                "phone_use_detected": bool(phone),
                "phone_confidence":   float(phone_conf),
                "head_pose": {
                    "pitch_deg": round(pitch, 1),
                    "yaw_deg":   round(yaw,   1),
                    "roll_deg":  0.0,
                }
            }
        }