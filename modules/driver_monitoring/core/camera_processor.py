"""
VIGYAAN — Camera Processor Thread
Coordinates webcam frames, runs MediaPipe FaceLandmarker, and generates annotated JPG streams.
Updated to use MediaPipe Tasks API (mediapipe >= 0.10, mp.solutions removed).
"""

import cv2
import time
import threading
import numpy as np
import urllib.request
import os
from datetime import datetime, timezone

import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode

from modules.driver_monitoring.core.fatigue_detector import FatigueDetector
from modules.driver_monitoring.core.distraction_detector import DistractionDetector

#MediaPipe model download 
_MODEL_URL  = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_landmarker.task")


def _ensure_model() -> bytes:
    if not os.path.exists(_MODEL_PATH):
        print("[CameraProcessor] Downloading face_landmarker.task (~2 MB)…")
        urllib.request.urlretrieve(_MODEL_URL, _MODEL_PATH)
        print("[CameraProcessor] Download complete.")
    with open(_MODEL_PATH, 'rb') as f:
        return f.read()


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
        self._latest_frame   = None

        # MediaPipe FaceLandmarker (Tasks API)
        model_buf  = _ensure_model()
        base_opts  = mp_python.BaseOptions(model_asset_buffer=model_buf)
        options    = FaceLandmarkerOptions(
            base_options=base_opts,
            running_mode=RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=False,
        )
        self._face_landmarker = FaceLandmarker.create_from_options(options)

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
        self._face_landmarker.close()

    def get_status(self):
        with self._lock:
            return dict(self._latest_payload)

    def get_video_frame(self):
        with self._lock:
            return self._latest_frame

    def _loop(self):
        cap = cv2.VideoCapture(self.camera_index)
        is_video_file = False
        if not cap.isOpened():
            print(f"[CameraProcessor] Camera {self.camera_index} not found. Attempting to fall back to demo_driver.mp4...")
            core_dir = os.path.dirname(os.path.abspath(__file__))
            demo_video_path = os.path.join(core_dir, "demo_driver.mp4")
            if not os.path.exists(demo_video_path):
                # Try project root
                demo_video_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(core_dir))), "demo_driver.mp4")
            
            cap = cv2.VideoCapture(demo_video_path)
            if not cap.isOpened():
                print(f"[CameraProcessor] ERROR: Cannot open camera {self.camera_index} or demo video.")
                self._running = False
                return
            is_video_file = True
            print(f"[CameraProcessor] Success: Running in demo video mode using {demo_video_path}")

        frame_interval = 1.0 / self.target_fps

        while self._running:
            t0 = time.time()
            ret, frame = cap.read()
            if not ret:
                if is_video_file:
                    # Loop video frame back to start
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(0.01)
                continue

            # Mirror for intuitive dashboard view
            frame = cv2.flip(frame, 1)

            # Downscale to 640×480 for performance
            h, w = frame.shape[:2]
            if w > 640 or h > 480:
                frame = cv2.resize(frame, (640, 480))
                h, w = 480, 640

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # Run FaceLandmarker (Tasks API)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result   = self._face_landmarker.detect(mp_image)

            if result.face_landmarks:
                landmarks = result.face_landmarks[0]   # list of NormalizedLandmark

                fatigue_res  = self.fatigue_detector.process(landmarks, w, h)
                # Pass BGR frame to distraction detector for YOLO phone detection
                distract_res = self.distraction_detector.process(landmarks, frame, w, h)

                payload = self._combine_results(fatigue_res, distract_res)
                self._draw_overlays(frame, landmarks, w, h, payload)
            else:
                self.fatigue_detector.reset()
                self.distraction_detector.reset()
                payload = self._no_face_payload()
                self._draw_no_face_overlay(frame)

            _, jpeg = cv2.imencode('.jpg', frame)

            with self._lock:
                self._latest_payload = payload
                self._latest_frame   = jpeg.tobytes()

            elapsed   = time.time() - t0
            sleep_for = frame_interval - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)

        cap.release()

    def _combine_results(self, fatigue, distraction):
        fatigue_score     = fatigue["fatigue_score"]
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
                **distraction["raw_signals"],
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
            "raw_signals":       None,
        }

    def _draw_overlays(self, frame, landmarks, w, h, payload):
        raw = payload["raw_signals"]

        # Eye landmark dots
        for idx in [362, 385, 387, 263, 373, 380, 33, 160, 158, 133, 153, 144]:
            cx = int(landmarks[idx].x * w)
            cy = int(landmarks[idx].y * h)
            color = (0, 0, 255) if raw.get("eye_closure_duration_sec", 0) > 0.5 else (0, 255, 255)
            cv2.circle(frame, (cx, cy), 2, color, -1)

        # Mouth landmark dots
        for idx in [61, 291, 81, 178, 13, 402, 311, 308]:
            cx = int(landmarks[idx].x * w)
            cy = int(landmarks[idx].y * h)
            color = (0, 0, 255) if raw.get("yawn_detected") else (0, 255, 0)
            cv2.circle(frame, (cx, cy), 2, color, -1)

        # Head pose vector
        pose  = raw.get("head_pose", {"pitch_deg": 0, "yaw_deg": 0})
        pitch = pose["pitch_deg"]
        yaw   = pose["yaw_deg"]
        nose_cx = int(landmarks[1].x * w)
        nose_cy = int(landmarks[1].y * h)
        vec_x   = int(nose_cx - yaw * 2.5)
        vec_y   = int(nose_cy + pitch * 2.5)
        cv2.line(frame, (nose_cx, nose_cy), (vec_x, vec_y), (0, 212, 255), 3)
        cv2.circle(frame, (vec_x, vec_y), 4, (0, 212, 255), -1)

        # Status text
        font    = cv2.FONT_HERSHEY_SIMPLEX
        f_color = (0, 0, 255) if payload["fatigue_score"] > 60 else (0, 255, 0)
        d_color = (0, 0, 255) if payload["distraction_score"] > 60 else (0, 255, 0)
        cv2.putText(frame, f"FATIGUE: {payload['fatigue_score']}%",      (20, 40),  font, 0.7, f_color, 2)
        cv2.putText(frame, f"DISTRACTION: {payload['distraction_score']}%", (20, 70), font, 0.7, d_color, 2)
        cv2.putText(frame, f"BEHAVIOR: {payload['behavior_category'].upper()}", (20, 100), font, 0.7, (255, 255, 0), 2)

        # Alert overlays
        if payload["behavior_category"] == "phone_use":
            cv2.rectangle(frame, (0, 0), (w, h), (0, 0, 255), 6)
            cv2.putText(frame, "!!! PHONE USE DETECTED !!!", (w // 2 - 180, h // 2), font, 0.9, (0, 0, 255), 3)
        elif raw.get("eye_closure_duration_sec", 0) >= 2.0:
            cv2.rectangle(frame, (0, 0), (w, h), (0, 0, 255), 6)
            cv2.putText(frame, "!!! MICROSLEEP ALERT !!!", (w // 2 - 150, h // 2), font, 0.9, (0, 0, 255), 3)

    def _draw_no_face_overlay(self, frame):
        h, w = frame.shape[:2]
        cv2.rectangle(frame, (0, 0), (w, h), (0, 165, 255), 4)
        cv2.putText(frame, "OUT OF FRAME / NO FACE DETECTED",
                    (w // 2 - 190, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)