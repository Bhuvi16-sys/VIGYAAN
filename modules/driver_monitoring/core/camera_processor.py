"""
VIGYAAN — Camera Processor Thread
Coordinates webcam frames, runs MediaPipe, and generates annotated JPG streams.
"""

import cv2
import time
import threading
import numpy as np
from datetime import datetime, timezone
import mediapipe as mp

from modules.driver_monitoring.core.fatigue_detector import FatigueDetector
from modules.driver_monitoring.core.distraction_detector import DistractionDetector


class CameraProcessor:
    def __init__(self, camera_index=0, target_fps=20):
        self.camera_index = camera_index
        self.target_fps   = target_fps
        self._lock        = threading.Lock()
        self._running     = False
        self._thread      = None

        # Detectors
        self.fatigue_detector     = FatigueDetector()
        self.distraction_detector = DistractionDetector()

        # Shared states
        self._latest_payload = self._no_face_payload()
        self._latest_frame   = None  # Raw JPEG bytes

        # MediaPipe Face Mesh
        self._mp_face = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def get_status(self):
        with self._lock:
            return dict(self._latest_payload)

    def get_video_frame(self):
        with self._lock:
            return self._latest_frame

    def _loop(self):
        cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            print(f"[CameraProcessor] ERROR: Cannot open camera {self.camera_index}.")
            self._running = False
            return

        frame_interval = 1.0 / self.target_fps

        while self._running:
            t0 = time.time()
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.01)
                continue

            # Mirror frame for intuitive dashboard view
            frame = cv2.flip(frame, 1)
            
            # Performance Optimization: Downscale frame to 640x480 to speed up MediaPipe processing
            h, w = frame.shape[:2]
            if w > 640 or h > 480:
                frame = cv2.resize(frame, (640, 480))
                h, w = 480, 640
                
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # Process Face Mesh
            result = self._mp_face.process(rgb)

            if result.multi_face_landmarks:
                landmarks = result.multi_face_landmarks[0].landmark

                # Run fatigue & distraction engines
                fatigue_res = self.fatigue_detector.process(landmarks, w, h)
                distract_res = self.distraction_detector.process(landmarks, rgb, w, h)

                # Combine outputs
                payload = self._combine_results(fatigue_res, distract_res)

                # Draw overlays on frame
                self._draw_overlays(frame, landmarks, w, h, payload)
            else:
                self.fatigue_detector.reset()
                self.distraction_detector.reset()
                payload = self._no_face_payload()
                self._draw_no_face_overlay(frame)

            # Encode frame to JPEG
            _, jpeg = cv2.imencode('.jpg', frame)
            
            with self._lock:
                self._latest_payload = payload
                self._latest_frame   = jpeg.tobytes()

            elapsed = time.time() - t0
            sleep_for = frame_interval - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)

        cap.release()

    def _combine_results(self, fatigue, distraction):
        # Determine overall category
        fatigue_score = fatigue["fatigue_score"]
        distraction_score = distraction["distraction_score"]
        behavior_category = distraction["behavior_category"]

        if behavior_category == "phone_use":
            category = "phone_use"
        elif fatigue_score > 60:
            category = "fatigued"
        elif behavior_category == "looking_away":
            category = "looking_away"
        else:
            category = "normal"

        return {
            "timestamp":         datetime.now(timezone.utc).isoformat(),
            "face_detected":     True,
            "fatigue_score":     fatigue_score,
            "distraction_score": distraction_score,
            "behavior_category": category,
            "confidence_score":  distraction["confidence_score"],
            "raw_signals": {
                **fatigue["raw_signals"],
                **distraction["raw_signals"]
            }
        }

    def _no_face_payload(self):
        return {
            "timestamp":         datetime.now(timezone.utc).isoformat(),
            "face_detected":     False,
            "fatigue_score":     -1,
            "distraction_score": -1,
            "behavior_category": "unknown",
            "confidence_score":  0.0,
            "raw_signals":       None
        }

    def _draw_overlays(self, frame, landmarks, w, h, payload):
        # 1. Draw subtle mesh indicators (eyes & mouth outer bounds)
        # Left eye landmarks
        for idx in [362, 385, 387, 263, 373, 380]:
            cx, cy = int(landmarks[idx].x * w), int(landmarks[idx].y * h)
            color = (0, 0, 255) if payload["raw_signals"]["eye_closure_duration_sec"] > 0.5 else (0, 255, 255)
            cv2.circle(frame, (cx, cy), 2, color, -1)

        # Right eye landmarks
        for idx in [33, 160, 158, 133, 153, 144]:
            cx, cy = int(landmarks[idx].x * w), int(landmarks[idx].y * h)
            color = (0, 0, 255) if payload["raw_signals"]["eye_closure_duration_sec"] > 0.5 else (0, 255, 255)
            cv2.circle(frame, (cx, cy), 2, color, -1)

        # Mouth landmarks
        for idx in [61, 291, 81, 178, 13, 402, 311, 308]:
            cx, cy = int(landmarks[idx].x * w), int(landmarks[idx].y * h)
            color = (0, 0, 255) if payload["raw_signals"]["yawn_detected"] else (0, 255, 0)
            cv2.circle(frame, (cx, cy), 2, color, -1)

        # 2. Draw head pose vector direction from Nose Tip (Landmark 1)
        pose = payload["raw_signals"]["head_pose"]
        pitch, yaw = pose["pitch_deg"], pose["yaw_deg"]
        nose_cx, nose_cy = int(landmarks[1].x * w), int(landmarks[1].y * h)
        # Scale movement factor
        vec_x = int(nose_cx - yaw * 2.5)
        vec_y = int(nose_cy + pitch * 2.5)
        cv2.line(frame, (nose_cx, nose_cy), (vec_x, vec_y), (0, 212, 255), 3)
        cv2.circle(frame, (vec_x, vec_y), 4, (0, 212, 255), -1)

        # 3. Draw On-screen status texts
        font = cv2.FONT_HERSHEY_SIMPLEX
        
        # Color palettes
        f_color = (0, 0, 255) if payload["fatigue_score"] > 60 else (0, 255, 0)
        d_color = (0, 0, 255) if payload["distraction_score"] > 60 else (0, 255, 0)
        
        cv2.putText(frame, f"FATIGUE: {payload['fatigue_score']}%", (20, 40), font, 0.7, f_color, 2)
        cv2.putText(frame, f"DISTRACTION: {payload['distraction_score']}%", (20, 70), font, 0.7, d_color, 2)
        cv2.putText(frame, f"BEHAVIOR: {payload['behavior_category'].upper()}", (20, 100), font, 0.7, (255, 255, 0), 2)

        # Draw warnings for severe states
        if payload["behavior_category"] == "phone_use":
            cv2.rectangle(frame, (0, 0), (w, h), (0, 0, 255), 6)
            cv2.putText(frame, "!!! PHONE USE DETECTED !!!", (w // 2 - 180, h // 2), font, 0.9, (0, 0, 255), 3)
        elif payload["raw_signals"]["eye_closure_duration_sec"] >= 2.0:
            cv2.rectangle(frame, (0, 0), (w, h), (0, 0, 255), 6)
            cv2.putText(frame, "!!! MICROSLEEP ALERT !!!", (w // 2 - 150, h // 2), font, 0.9, (0, 0, 255), 3)

    def _draw_no_face_overlay(self, frame):
        h, w = frame.shape[:2]
        cv2.rectangle(frame, (0, 0), (w, h), (0, 165, 255), 4)
        cv2.putText(frame, "OUT OF FRAME / NO FACE DETECTED", (w // 2 - 190, h // 2), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
