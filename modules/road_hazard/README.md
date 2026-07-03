# 🚗 VIGYAAN – Road Hazard Detection Service

An Edge AI perception module developed for the VIGYAAN hackathon project.

This module detects road hazards using Computer Vision and exposes structured hazard information through a FastAPI service for downstream Context Reasoning.

---

## Features

- Real-time road hazard detection
- Dual YOLO architecture
- Vehicle detection
- Pedestrian detection
- Animal detection
- Road damage detection
- Distance estimation
- Severity estimation
- FastAPI REST API
- Structured JSON output
- OpenCV visualization dashboard

---

## System Architecture

Front Camera
        │
        ▼
Frame Acquisition
        │
        ▼
Dual YOLO Detection
├── COCO Model
└── Custom Road Damage Model
        │
        ▼
Detection Fusion
        │
        ▼
Risk Engine
        │
        ▼
FastAPI API
        │
        ▼
Context Reasoning Engine

---

## Tech Stack

Python 3.11

Ultralytics YOLOv8

OpenCV

FastAPI

NumPy

Pydantic

---

## Folder Structure

road-hazard-detection/

app.py

src/

model/

data/

docs/

---

## Installation

pip install -r requirements.txt

---

## Run Dashboard

python app.py

---

## Run API

uvicorn src.api:app --reload

---

## API Endpoint

POST /detect

Returns

- Hazard Type
- Confidence
- Distance
- Severity
- Bounding Box

---

## Example Response

```json
{
  "module": "Road Hazard Detection",
  "status": "success",
  "hazard_count": 3,
  "hazards": [
    {
      "type": "Road Damage",
      "confidence": 0.91,
      "distance": 6.2,
      "severity": "High"
    }
  ]
}
```

---

## Future Improvements

- ByteTrack Integration
- TensorRT Optimization
- Multi-camera Support
- Depth Estimation
- Edge Deployment (Jetson Orin Nano)