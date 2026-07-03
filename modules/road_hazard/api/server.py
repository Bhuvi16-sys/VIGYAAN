"""
server.py

FastAPI Server for VIGYAAN Road Hazard Detection Module.
"""

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import cv2
import numpy as np

from core.schemas import DetectionResponse
from core.services import RoadHazardService

# ==========================================================
# FastAPI App
# ==========================================================

app = FastAPI(
    title="VIGYAAN - Road Hazard Detection API",
    description="Real-time Road Hazard Detection Service",
    version="1.0.0"
)

# ==========================================================
# CORS
# ==========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================================
# Service
# ==========================================================

service = RoadHazardService()

# ==========================================================
# Startup / Shutdown
# ==========================================================

@app.on_event("startup")
def startup():

    print("=" * 60)
    print("Starting Road Hazard Detection Service...")
    print("=" * 60)

    service.start()

    print("[INFO] Service Started")


@app.on_event("shutdown")
def shutdown():

    print("[INFO] Stopping Service...")

    service.stop()

    print("[INFO] Service Stopped")

# ==========================================================
# Health Check
# ==========================================================

@app.get("/")
def root():

    return {

        "module": "Road Hazard Detection",

        "project": "VIGYAAN",

        "status": "Running",

        "version": "1.0.0"

    }

# ==========================================================
# REAL-TIME DETECTION
# ==========================================================

@app.get(
    "/detect",
    response_model=DetectionResponse
)
def get_latest_detection():

    """
    Returns the latest webcam detection.

    Used by the Context Reasoning Engine.
    """

    return service.get_latest_result()

# ==========================================================
# IMAGE DETECTION (Testing)
# ==========================================================

@app.post(
    "/detect",
    response_model=DetectionResponse
)
async def detect_image(
    file: UploadFile = File(...)
):

    try:

        contents = await file.read()

        image = cv2.imdecode(

            np.frombuffer(contents, np.uint8),

            cv2.IMREAD_COLOR

        )

        if image is None:

            raise HTTPException(

                status_code=400,

                detail="Invalid image."

            )

        return service.process_image(image)

    except HTTPException:

        raise

    except Exception as e:

        raise HTTPException(

            status_code=500,

            detail=str(e)

        )

# ==========================================================
# Run
# ==========================================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(

        "api.server:app",

        host="0.0.0.0",

        port=8000,

        reload=True

    )