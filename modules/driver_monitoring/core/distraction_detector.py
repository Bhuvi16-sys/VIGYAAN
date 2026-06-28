"""
VIGYAAN — Distraction Detector (Vaibhav's Domain)
Specialized class for head pose estimation and phone usage detection.
"""

import cv2
import numpy as np
import mediapipe as mp

# Constants
YAW_THRESHOLD   = 20.0
PITCH_THRESHOLD = -15.0
ROLL_THRESHOLD  = 15.0

MODEL_POINTS = np.array([
    (0.0,    0.0,    0.0),     # Nose tip
    (0.0,   -330.0, -65.0),    # Chin
    (-225.0, 170.0, -135.0),   # Left eye left corner
    (225.0,  170.0, -135.0),   # Right eye right corner
    (-150.0, -150.0, -125.0),  # Left mouth corner
    (150.0,  -150.0, -125.0),  # Right mouth corner
], dtype=np.float64)

POSE_LANDMARK_IDS = [1, 152, 263, 33, 287, 57]


def _head_pose(landmarks, img_w, img_h):
    image_points = np.array([
        [landmarks[i].x * img_w, landmarks[i].y * img_h]
        for i in POSE_LANDMARK_IDS
    ], dtype=np.float64)

    focal_length = img_w
    center = (img_w / 2, img_h / 2)
    cam_matrix = np.array([
        [focal_length, 0,           center[0]],
        [0,           focal_length, center[1]],
        [0,           0,            1        ]
    ], dtype=np.float64)
    dist_coeffs = np.zeros((4, 1))

    _, rvec, _ = cv2.solvePnP(
        MODEL_POINTS, image_points, cam_matrix, dist_coeffs,
        flags=cv2.SOLVEPNP_ITERATIVE
    )
    rmat, _ = cv2.Rodrigues(rvec)
    angles, *_ = cv2.RQDecomp3x3(rmat)
    pitch, yaw, roll = angles[0], angles[1], angles[2]
    return float(pitch), float(yaw), float(roll)


class DistractionDetector:
    def __init__(self, alpha=0.3):
        self._alpha = alpha
        # Setup MediaPipe Hands for phone detection
        self._mp_hands = mp.solutions.hands.Hands(
            max_num_hands=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        self.reset()

    def reset(self):
        self._ema_distraction   = 0.0
        self.simulated_phone_use = False

    def process(self, face_landmarks, rgb_frame, img_w, img_h):
        # 1. Head Pose Estimation
        try:
            pitch, yaw, roll = _head_pose(face_landmarks, img_w, img_h)
        except Exception:
            pitch, yaw, roll = 0.0, 0.0, 0.0

        looking_away = abs(yaw) > YAW_THRESHOLD or pitch < PITCH_THRESHOLD or abs(roll) > ROLL_THRESHOLD

        # 2. Hand & Phone usage detection
        hand_detected = False
        phone_use_detected = False
        confidence = 0.8  # Default confidence for face landmarks tracking

        # Process frame for hand landmarks
        hand_result = self._mp_hands.process(rgb_frame)
        if hand_result.multi_hand_landmarks:
            hand_detected = True
            # Get hand coordinates
            hand_lms = hand_result.multi_hand_landmarks[0].landmark
            # Check if any hand landmark (e.g. thumb tip, wrist) is close to face cheek/ear areas
            # Nose tip landmark is face_landmarks[1]
            nose = face_landmarks[1]
            # Hand wrist is hand_lms[0]
            # If the wrist or fingertips are close to the head in 2D space, flag phone use
            wrist = hand_lms[0]
            dist_to_nose = np.sqrt((wrist.x - nose.x)**2 + (wrist.y - nose.y)**2)
            if dist_to_nose < 0.25:  # Hand is raised near face
                phone_use_detected = True
                confidence = float(hand_result.multi_handedness[0].classification[0].score)

        # Apply simulation override
        if self.simulated_phone_use:
            phone_use_detected = True
            confidence = 1.0

        # 3. Calculate Distraction Score
        if phone_use_detected:
            raw_distraction = 95.0
        elif looking_away:
            raw_distraction = 70.0
        else:
            # Minor deviation scaling
            dev_score = (abs(yaw) / YAW_THRESHOLD) * 30 + (abs(pitch) / abs(PITCH_THRESHOLD)) * 20
            raw_distraction = min(40.0, dev_score)

        self._ema_distraction = self._alpha * raw_distraction + (1 - self._alpha) * self._ema_distraction

        # 4. Categorize behavior
        if phone_use_detected:
            category = "phone_use"
        elif looking_away:
            category = "looking_away"
        else:
            category = "normal"

        return {
            "distraction_score": int(round(self._ema_distraction)),
            "behavior_category": category,
            "confidence_score": round(float(confidence), 2),
            "raw_signals": {
                "looking_away": bool(looking_away),
                "phone_use_detected": bool(phone_use_detected),
                "hand_detected": bool(hand_detected),
                "head_pose": {
                    "pitch_deg": round(float(pitch), 1),
                    "yaw_deg":   round(float(yaw), 1),
                    "roll_deg":  round(float(roll), 1),
                }
            }
        }
