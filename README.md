# VIGYAAN — Driver Intelligence Module

> **Your part of VIGYAAN.** Handles Driver Monitoring + OBD-II Simulation.  
> Exposes a clean JSON API on `localhost:5001` for the Context Reasoning Engine.

---

## Folder Structure

```
vigyaan_driver_monitor/
├── core/
│   ├── driver_monitor.py   ← fatigue & distraction detection (MediaPipe)
│   └── obd_simulator.py    ← realistic OBD-II + vehicle health simulation
├── api/
│   └── server.py           ← Flask REST API (port 5001)
├── dashboard/
│   └── index.html          ← live visual dashboard (open in browser)
├── tests/
│   └── test_modules.py     ← self-test (no camera needed)
├── run.py                  ← START HERE
└── requirements.txt
```

---

## Setup (one time)

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
```

---

## Running

```bash
# Optional: run tests first (no camera needed)
python tests/test_modules.py

# Start the full module
python run.py
```

Then open `dashboard/index.html` in your browser — it auto-polls the API every second.

---

## API Reference

**Base URL:** `http://localhost:5001`

### `GET /health`
Service liveness check.
```json
{ "status": "ok", "service": "vigyaan-driver-module", "port": 5001 }
```

---

### `GET /driver/status`
Latest driver monitoring snapshot.

| Field | Type | Range | Notes |
|---|---|---|---|
| `face_detected` | bool | — | false if no face in frame |
| `fatigue_score` | int | 0–100 | -1 if no face |
| `distraction_score` | int | 0–100 | -1 if no face |
| `raw_signals.ear` | float | 0.0–0.4 | < 0.21 = eye closing |
| `raw_signals.eye_closure_duration_sec` | float | 0.0–5.0 | > 2.0 = microsleep |
| `raw_signals.blink_rate_per_min` | int | 0–40 | normal = 12–20 |
| `raw_signals.yawn_count_last_60s` | int | 0–10 | rolling 60s window |
| `raw_signals.head_pose.yaw_deg` | float | -90 to +90 | >±20 = looking away |
| `raw_signals.looking_away` | bool | — | true if yaw>20° or drooping |

**No face detected response:**
```json
{
  "timestamp": "...",
  "face_detected": false,
  "fatigue_score": -1,
  "distraction_score": -1,
  "raw_signals": null
}
```
> ⚠️ Treat `-1` as **data unavailable**, not safe/zero.

---

### `GET /obd/status`
Latest vehicle telemetry.

```json
{
  "timestamp": "...",
  "scenario": "normal",
  "obd": {
    "speed_kmh": 62.3,
    "rpm": 2100,
    "throttle_pct": 28.4,
    "battery_voltage": 14.1,
    "coolant_temp_c": 89.0,
    "fuel_level_pct": 71.2,
    "dtc_codes": []
  },
  "telemetry": {
    "brake_wear_pct": 18.3,
    "tire_pressure_psi": 33.5,
    "suspension_g": 0.12,
    "odometer_km": 24821,
    "trip_km": 14.7,
    "engine_on_sec": 530
  },
  "health": {
    "overall": 91,
    "brake": 88,
    "battery": 95,
    "coolant": 100,
    "tire": 96
  },
  "alerts": {
    "brake_critical": false,
    "battery_low": false,
    "overheating": false,
    "tire_pressure_low": false,
    "dtc_active": false
  }
}
```

---

### `GET /combined/status` ← **recommended for Context Reasoning Engine**
Returns both driver and vehicle data in one call:
```json
{
  "driver":  { ...driver/status response... },
  "vehicle": { ...obd/status response... }
}
```

---

### `POST /obd/scenario`
Switch simulation scenario (for demos).
```bash
curl -X POST http://localhost:5001/obd/scenario \
     -H "Content-Type: application/json" \
     -d '{"scenario": "critical"}'
```

| Scenario | What it simulates |
|---|---|
| `normal` | Healthy vehicle, moderate driving |
| `degraded` | Worn brakes, low battery, high coolant |
| `critical` | Near-failure across multiple systems, DTCs active |

---

## Update Frequency

| Layer | Rate |
|---|---|
| Camera processing | 20 FPS |
| API JSON output | 1 second |
| OBD simulation tick | 1 second |
| Blink rate / yawn count | Rolling 60-second window |
| Fatigue/distraction scores | EMA smoothed (α=0.3) |

---

## For your teammates

- **Port:** `5001` — don't change this
- **Poll:** `/combined/status` every 1 second
- **No-face rule:** if `face_detected=false`, treat scores as unavailable, **not zero**
- **Health scores:** 0–100 where **100 = perfect condition**
- **Alert flags:** boolean — use these directly in Context Reasoning Engine logic
