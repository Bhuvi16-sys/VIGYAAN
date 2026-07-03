"""
camera.py

Camera utility for the Road Hazard Detection Service.
"""

from typing import Optional
import cv2


class Camera:

    def __init__(
        self,
        source: int | str = 0,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ):

        self.cap = cv2.VideoCapture(source)

        if not self.cap.isOpened():
            raise RuntimeError(
                f"Unable to open camera/video source: {source}"
            )

        if width:
            self.cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                width,
            )

        if height:
            self.cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                height,
            )

    # ----------------------------------------

    def read(self):

        return self.cap.read()

    # ----------------------------------------

    def release(self):

        self.cap.release()

    # ----------------------------------------

    def fps(self):

        fps = self.cap.get(
            cv2.CAP_PROP_FPS
        )

        return fps if fps > 0 else 30