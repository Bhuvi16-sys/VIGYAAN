# Road Hazard Detection API

## Endpoint

POST /detect

---

## Input

Multipart Form

Field:

image

Type:

UploadFile

---

## Response

```json
{
    "module":"Road Hazard Detection",
    "status":"success",
    "processing_time_ms":70,
    "hazard_count":2,
    "hazards":[
        {
            "type":"Vehicle",
            "confidence":0.92,
            "distance":8.2,
            "severity":"High",
            "bbox":[120,80,300,240]
        }
    ]
}
```