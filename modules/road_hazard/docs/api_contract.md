# API Contract

## Module

Road Hazard Detection Service

---

# Base URL

```
http://localhost:8000
```

---

# Health Check

## GET /

Returns service status.

### Response

```json
{
    "module": "Road Hazard Detection",
    "project": "VIGYAAN",
    "status": "Running",
    "version": "1.0.0"
}
```

---

# Live Detection

## GET /detect

Returns the latest hazards detected from the live webcam stream.

No request body required.

### Response

```json
{
    "module": "Road Hazard Detection",
    "status": "success",
    "timestamp": "2026-07-03T12:40:10Z",
    "processing_time_ms": 46.2,
    "hazard_count": 2,
    "hazards": [
        {
            "type": "Road Damage",
            "sub_type": "Pothole",
            "confidence": 0.94,
            "distance": 5.6,
            "severity": "High",
            "bbox": {
                "x1": 122,
                "y1": 234,
                "x2": 308,
                "y2": 402
            }
        },
        {
            "type": "Vehicle",
            "sub_type": "Car",
            "confidence": 0.89,
            "distance": 18.2,
            "severity": "Medium",
            "bbox": {
                "x1": 410,
                "y1": 210,
                "x2": 610,
                "y2": 430
            }
        }
    ]
}
```

---

# Image Detection

## POST /detect

Performs hazard detection on a single uploaded image.

### Request

Content-Type

```
multipart/form-data
```

Field

```
file
```

Type

```
Image
```

Supported Formats

- JPG
- JPEG
- PNG

---

### Successful Response

HTTP

```
200 OK
```

Body

```json
{
    "module": "Road Hazard Detection",
    "status": "success",
    "timestamp": "2026-07-03T12:45:10Z",
    "processing_time_ms": 53.4,
    "hazard_count": 1,
    "hazards": [
        {
            "type": "Road Damage",
            "sub_type": "Pothole",
            "confidence": 0.97,
            "distance": 4.8,
            "severity": "Critical",
            "bbox": {
                "x1": 102,
                "y1": 250,
                "x2": 312,
                "y2": 430
            }
        }
    ]
}
```

---

# Hazard Schema

| Field | Type | Description |
|---------|------|-------------|
| type | String | General hazard category |
| sub_type | String | Original detected object |
| confidence | Float | Detection confidence |
| distance | Float | Estimated distance (meters) |
| severity | String | Low / Medium / High / Critical |
| bbox | Object | Bounding box coordinates |

---

# Bounding Box Schema

```json
{
    "x1": 120,
    "y1": 220,
    "x2": 310,
    "y2": 400
}
```

---

# Error Responses

## Invalid Image

HTTP

```
400 Bad Request
```

```json
{
    "detail": "Invalid image."
}
```

---

## Internal Error

HTTP

```
500 Internal Server Error
```

```json
{
    "detail": "Error description"
}
```

---

# Notes

- Hazard severity represents the severity of an individual detected hazard.
- The service does not compute overall driving risk.
- Driving decisions are performed by the Context Reasoning Engine.
- The API is stateless and returns the latest perception output.