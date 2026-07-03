# VIGYAAN — Context Reasoning Engine

> **Module owner:** Akanksha  
> **Port:** `5004`  
> **Part of:** VIGYAAN — Vehicle Intelligence Grid for Yielding Adaptive Autonomous Navigation

---

## What This Module Does

The Context Reasoning Engine is the integration layer of VIGYAAN. It receives live readings from all four input modules — driver fatigue, driver distraction, OBD-II vehicle health, and road hazard detection — and fuses them into **one unified context-aware risk assessment** instead of four separate alerts.

The core idea: fatigue alone might be a caution. Fatigue + worn brakes + wet road + sharp curve ahead is a critical emergency. A simple alert system can't tell the difference. This engine can.

**Output per tick:**
```json
{
  "overall_risk_score": 70.5,
  "risk_level": "HIGH",
  "urgency": "WARNING",
  "contributing_factors": ["Driver fatigue", "Brake wear", "Road hazard: wet_road"],
  "override_triggered": null,
  "recommendations": {
    "summary": "CRITICAL: Multiple simultaneous risk factors. Reduce speed immediately.",
    "factor_actions": [
      { "factor": "Driver fatigue",        "action": "Stop driving. Severe fatigue detected — rest immediately." },
      { "factor": "Brake wear",            "action": "Increase following distance. Brake wear is at 72% — service required." },
      { "factor": "Road hazard: wet_road", "action": "Wet road conditions. Brake early, steer smoothly." }
    ],
    "speed_advice": "Reduce speed immediately. Do not exceed 50 km/h.",
    "urgency": "WARNING"
  }
}
```

---

## Folder Structure

```
context_engine/
├── schema/
│   └── input_schema.json       # shared data contract — all teammates output to this spec
├── mock_data/
│   └── generator.py            # fake data generator + 3 scripted demo scenarios
├── engine/
│   ├── __init__.py             # exposes compute_context_risk()
│   ├── fusion.py               # normalises each module's raw output to 0-100 concern scores
│   ├── rules.py                # weighted scoring + multiplicative compounding + hard overrides
│   └── recommendations.py     # maps risk result to factor-specific grouped actions
├── api/
│   ├── __init__.py
│   └── server.py               # Flask server (port 5004): /risk  /risk/stream  /risk/mock
├── tests/
│   └── test_engine.py          # 88 behavioural tests — run before every integration step
├── run_demo.py                 # narrated terminal demo for judge walkthrough
└── README.md                   # this file
```

---

## How to Run

### 1. Install dependencies
```bash
pip install flask requests
```

### 2. Run the demo (standalone, no teammates needed)
```bash
# from vigyaan_driver_monitor/context_engine/
python run_demo.py                   # rainfall scenario (default)
python run_demo.py --scenario dist   # distraction / phone override
python run_demo.py --scenario all    # all three scenarios
python run_demo.py --fast            # no pauses (quick check)
```

### 3. Start the API server (mock mode)
```bash
python api/server.py
# → runs on http://localhost:5004
# → cycles through rainfall scenario automatically
```

### 4. Switch to live mode (integration day)
In `api/server.py`, change:
```python
USE_MOCK = True   →   USE_MOCK = False
```
Then confirm teammate ports match `MODULE_URLS` in the same file.

### 5. Run tests
```bash
python tests/test_engine.py
# → 88 tests, all should pass
```

---

## API Endpoints

| Route | Method | Description |
|---|---|---|
| `/health` | GET | Liveness check — returns mode and timestamp |
| `/risk` | GET | Latest risk result (dashboard-friendly JSON) |
| `/risk?debug=true` | GET | Same + full normalized module data |
| `/risk/stream` | GET | Server-Sent Events stream for live dashboard |
| `/risk/mock` | POST | Run engine on a manually POSTed tick |

**Example — poll latest risk:**
```bash
curl http://localhost:5004/risk
```

**Example — POST a custom tick for testing:**
```bash
curl -X POST http://localhost:5004/risk/mock \
     -H "Content-Type: application/json" \
     -d '{"fatigue_module": {"fatigue_score": 85, "face_detected": true, "eye_closure_detected": true, "yawn_count_last_minute": 3}}'
```

---

## How the Engine Works

### Three-layer logic (in `rules.py`)

**Layer 1 — Hard Overrides**  
A short list of single signals so severe they force HIGH risk regardless of other factors. Currently: phone usage detected, eyes-closed severe fatigue (score ≥ 60), imminent hazard (severity ≥ 80 within 20m). Overrides guarantee a minimum score of 66 (HIGH), but the compounded score still runs — whichever is higher wins.

**Layer 2 — Base Weighted Score**  
Each module's normalised concern score is combined using fixed weights:

| Module | Weight |
|---|---|
| Fatigue | 30% |
| Distraction | 25% |
| Road Hazard | 25% |
| OBD-II | 20% |

**Layer 3 — Multiplicative Compounding**  
For each additional module beyond the first that crosses the "active" threshold (score ≥ 35), the base score gets boosted by ×1.25. Two active modules → ×1.25. Three → ×1.50. Capped at ×2.0.

This is what makes the engine behave differently from a simple alert system — co-occurring risks multiply, not just add.

### Risk thresholds

| Score | Level | Urgency |
|---|---|---|
| 0–34 | LOW | NONE |
| 35–64 | MEDIUM | CAUTION |
| 65–79 | HIGH | WARNING |
| 80–100 | HIGH | CRITICAL |

---

## Integration — What Each Teammate's Module Must Output

Each module's Flask server must expose a `/status` endpoint returning JSON shaped per `schema/input_schema.json`. Key fields:

**Fatigue module (Bhuvi) — port 5001:**
```json
{ "fatigue_score": 0-100, "eye_closure_detected": bool, "yawn_count_last_minute": int, "face_detected": bool }
```

**Distraction module (Vaibhav) — port 5001 (same server):**
```json
{ "distraction_score": 0-100, "looking_away_from_road": bool, "phone_usage_detected": bool, "confidence": 0-1 }
```

**OBD-II module (Divyam) — port 5002:**
```json
{ "speed_kmh": float, "brake_wear_pct": 0-100, "battery_health_pct": 0-100, "coolant_temp_c": float, "dtc_codes": [] }
```

**Road hazard module (Jatin) — port 5003:**
```json
{ "hazard_detected": bool, "hazard_type": "pothole|wet_road|obstacle|pedestrian|sharp_curve|none", "severity": 0-100, "distance_m": float|null }
```

> **Note:** If a module's server is not running, the engine handles it gracefully — that module is marked invalid and excluded from scoring. The engine never crashes on missing data.

---

## Demo Scenarios

Three scripted sequences in `mock_data/generator.py`:

**`RAINFALL_SCENARIO`** — the project's main example from the doc. Five ticks: normal → fatigue rises → rain/wet road → brake wear flagged → sharp curve ahead. Demonstrates LOW → MEDIUM → HIGH escalation with compounding.

**`DISTRACTION_SCENARIO`** — three ticks showing phone usage triggering an immediate override (HIGH), then phone + pedestrian compounding beyond the override floor.

**`BASELINE_SCENARIO`** — two clean ticks that stay LOW throughout. Validates no false positives on calm driving.

---

## Key Design Decisions

**Why not just average the four scores?**  
A simple average undersells risk when multiple factors co-occur. Fatigue (score 65) + wet road (score 50) averaged = 57.5 (MEDIUM). The same two factors compounded = 71 (HIGH). The compounding model better reflects how real-world risk works — each additional hazard makes every other hazard more dangerous.

**Why hard overrides?**  
Pure multiplicative compounding has a gap: if phone usage is the *only* active signal, there's nothing to multiply against, so it'd read low. Phone use while driving is unconditionally dangerous regardless of road/vehicle conditions — so it gets a direct override.

**Why is the engine a separate Flask server and not a library import?**  
Matches the team's architecture (each module runs independently). Also means the dashboard can consume risk data without any Python dependency on the engine — just an HTTP call.

**Why `USE_MOCK = True` by default?**  
The engine should be fully runnable and demo-able even when no teammate's module is live. Flipping one flag is safer than commenting out blocks of code under pressure the night before submission.