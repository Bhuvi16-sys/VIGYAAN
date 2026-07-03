# VIGYAAN – Road Hazard Detection Service

## Overview

The Road Hazard Detection Service is an independent Edge AI perception module developed as part of the **VIGYAAN (Vehicle Intelligence Grid for Yielding Adaptive Autonomous Navigation)** project.

The service continuously analyzes frames from a front-facing camera using Computer Vision models and exposes structured hazard information through a REST API. The detected hazards are consumed by the Context Reasoning Engine, which combines them with driver state, vehicle health, GPS, and other sensor inputs to generate intelligent driving insights.

---

## Features

- Real-time road scene analysis
- Dual YOLO-based detection pipeline
- Vehicle detection
- Pedestrian detection
- Animal detection
- Road damage (potholes/cracks) detection
- Distance estimation
- Hazard severity estimation
- REST API for Context Reasoning Engine integration
- Live webcam visualization for testing

---

## System Architecture

```
                Front Camera
                      │
                      ▼
        Road Hazard Detection Service
                      │
        ┌─────────────┴─────────────┐
        ▼                           ▼
   COCO YOLOv8             Custom Road Damage YOLO
        │                           │
        └─────────────┬─────────────┘
                      ▼
              Hazard Fusion
                      ▼
               Risk Engine
                      ▼
             Structured JSON
                      ▼
       Context Reasoning Engine
```

---

## Detected Hazards

### Vehicles

- Car
- Truck
- Bus
- Motorcycle
- Bicycle

### Vulnerable Road Users

- Pedestrian

### Animals

- Dog
- Cat
- Cow
- Horse
- Sheep
- Bird

### Road Damage

- Pothole
- Longitudinal Crack
- Crocodile Crack

---

## Folder Structure

```
road_hazard/

├── api/
│   └── server.py
│
├── core/
│   ├── camera.py
│   ├── config.py
│   ├── detector.py
│   ├── risk_engine.py
│   ├── schemas.py
│   ├── services.py
│   └── utils.py
│
├── model/
│   ├── yolov8n.pt
│   └── best.pt
│
├── tests/
│
├── data/
│
├── docs/
│
├── run.py
├── requirements.txt
└── README.md
```

---

## Installation

Create a virtual environment

```bash
python -m venv .venv
```

Activate

Windows

```bash
.venv\Scripts\activate
```

Linux/Mac

```bash
source .venv/bin/activate
```

Install dependencies

```bash
pip install -r requirements.txt
```

---

## Running the API

```bash
uvicorn api.server:app --reload
```

Swagger UI

```
http://127.0.0.1:8000/docs
```

---

## Running Live Webcam Demo

```bash
python run.py
```

---

## API

### GET /detect

Returns the latest hazards detected from the live webcam stream.

### POST /detect

Accepts an uploaded image and returns hazard detection results.

---

## Technology Stack

- Python
- FastAPI
- OpenCV
- Ultralytics YOLOv8
- Pydantic
- NumPy

---

## Output

The service returns structured hazard information including:

- Hazard category
- Specific object type
- Detection confidence
- Estimated distance
- Hazard severity
- Bounding box coordinates

---

## Integration

This module is designed to integrate with the Context Reasoning Engine through REST APIs.

The module **does not** perform driving decisions or overall risk assessment.

Its responsibility ends at hazard perception and reporting.

---

## Authors

VIGYAAN Hackathon Team

Road Hazard Detection Module