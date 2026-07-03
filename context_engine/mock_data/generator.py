"""
VIGYAAN Context Reasoning Engine - Mock Data Generator
--------------------------------------------------------
Simulates the 4 input modules (fatigue, distraction, OBD-II, road hazard)
so the Context Engine can be built and tested BEFORE real teammate modules
are ready. Matches the field shapes defined in schema/input_schema.json.

Two modes:
1. random_tick()  -> generates one random-but-plausible reading per module
2. SCENARIOS       -> scripted sequences (e.g. the doc's rainfall example)
                      for repeatable demo-ready testing
"""

import random
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. RANDOM MODE - quick smoke testing
# ---------------------------------------------------------------------------

def random_driver_monitoring():
    """
    Emits Bhuvi's actual driver_monitoring module JSON format.
    One response covers BOTH fatigue and distraction.
    """
    fatigue_score = random.randint(0, 100)
    distraction_score = random.randint(0, 100)
    face_detected = random.random() > 0.05  # 95% chance face visible
    if not face_detected:
        return {
            "timestamp": _now(), "face_detected": False,
            "fatigue_score": -1, "distraction_score": -1,
            "behavior_category": "unknown", "confidence_score": 0.0,
            "raw_signals": None,
        }
    phone_use = distraction_score > 80 and random.random() > 0.6
    return {
        "timestamp": _now(),
        "face_detected": True,
        "fatigue_score": fatigue_score,
        "distraction_score": distraction_score,
        "behavior_category": "normal" if fatigue_score < 40 else "fatigued",
        "confidence_score": round(random.uniform(0.75, 0.99), 2),
        "raw_signals": {
            "ear": round(random.uniform(0.20, 0.35), 3),
            "eye_closure_duration_sec": round(random.uniform(0, 0.5), 2) if fatigue_score > 60 else 0.0,
            "blink_rate_per_min": random.randint(8, 25),
            "yawn_detected": fatigue_score > 60 and random.random() > 0.5,
            "yawn_count_last_60s": random.randint(0, 4) if fatigue_score > 50 else 0,
            "looking_away": distraction_score > 60,
            "phone_use_detected": phone_use,
            "phone_confidence": round(random.uniform(0.7, 0.99), 2) if phone_use else 0.0,
            "head_pose": {
                "pitch_deg": round(random.uniform(-10, 10), 1),
                "yaw_deg":   round(random.uniform(-30, 30), 1),
                "roll_deg":  round(random.uniform(-5, 5), 1),
            },
        },
    }


# Aliases so existing code that calls random_fatigue/random_distraction still works
def random_fatigue():
    return random_driver_monitoring()

def random_distraction():
    return random_driver_monitoring()


def random_obd():
    """Emits Divyam's actual obd_telemetry module JSON format (nested)."""
    brake_health  = random.randint(50, 100)
    battery_health= random.randint(60, 100)
    coolant_temp  = round(random.uniform(75, 110), 1)
    brake_wear    = round(100 - brake_health + random.uniform(-5, 5), 1)
    brake_critical= brake_health < 30
    overheating   = coolant_temp > 105
    battery_low   = battery_health < 40
    return {
        "timestamp": _now(),
        "scenario": "normal",
        "engine_on": True,
        "obd": {
            "speed_kmh":      round(random.uniform(0, 120), 1),
            "rpm":            random.randint(800, 4000),
            "gear":           random.randint(1, 5),
            "throttle_pct":   round(random.uniform(0, 80), 1),
            "battery_voltage":round(random.uniform(11.8, 14.4), 2),
            "coolant_temp_c": coolant_temp,
            "fuel_level_pct": round(random.uniform(5, 100), 1),
            "engine_load_pct":random.randint(10, 90),
            "dtc_codes":      [],
        },
        "telemetry": {
            "brake_wear_pct":      round(brake_wear, 1),
            "tire_pressure_psi":   round(random.uniform(28, 36), 1),
            "steering_angle_deg":  round(random.uniform(-30, 30), 1),
            "acceleration_ms2":    round(random.uniform(-3, 3), 3),
            "brake_pct":           round(random.uniform(0, 100), 1),
            "odometer_km":         random.randint(10000, 100000),
            "trip_km":             round(random.uniform(0, 50), 2),
            "engine_on_sec":       random.randint(60, 3600),
        },
        "health": {
            "overall":          min(brake_health, battery_health, 100 - max(0, int(coolant_temp - 95))),
            "brake":            brake_health,
            "battery":          battery_health,
            "coolant":          max(0, 100 - max(0, int(coolant_temp - 95)) * 5),
            "tire":             random.randint(70, 100),
            "fuel":             random.randint(20, 100),
            "battery_capacity": random.randint(80, 100),
        },
        "alerts": {
            "brake_critical":    brake_critical,
            "battery_low":       battery_low,
            "overheating":       overheating,
            "tire_pressure_low": False,
            "fuel_low":          False,
            "fuel_critical":     False,
            "suspension_spike":  False,
            "dtc_active":        False,
            "dtc_codes":         [],
        },
    }


def random_hazard():
    """Emits Jatin's actual road_hazard module JSON format."""
    _OPTIONS = [
        ("none",        None,         None),
        ("Road Damage", "Pothole",    "Medium"),
        ("Pedestrian",  "Person",     "High"),
        ("Vehicle",     "Car",        "Medium"),
        ("Vehicle",     "Motorcycle", "High"),
        ("Vehicle",     "Truck",      "Medium"),
    ]
    h_concept, h_type, h_sub = random.choice(_OPTIONS)

    if h_concept == "none":
        return {
            "module": "Road Hazard Detection",
            "status": "success",
            "timestamp": _now(),
            "hazard_count": 0,
            "hazards": [],
        }

    sev = random.choice(["Low", "Medium", "High", "Critical"])
    dist = round(random.uniform(4, 40), 1)
    return {
        "module": "Road Hazard Detection",
        "status": "success",
        "timestamp": _now(),
        "hazard_count": 1,
        "hazards": [{
            "type": h_type,
            "sub_type": h_sub,
            "confidence": round(random.uniform(0.5, 0.95), 2),
            "distance": dist,
            "severity": sev,
            "bbox": {"x1": 0, "y1": 0, "x2": 100, "y2": 100},
        }],
    }


def random_tick():
    """One random reading from all 4 modules - useful for quick smoke tests."""
    return {
        "fatigue_module": random_fatigue(),
        "distraction_module": random_distraction(),
        "obd_module": random_obd(),
        "road_hazard_module": random_hazard(),
    }


# ---------------------------------------------------------------------------
# 2. SCRIPTED SCENARIOS - repeatable, demo-ready sequences
# ---------------------------------------------------------------------------
# Each scenario is a list of "ticks". Each tick is a full snapshot of all
# 4 modules at one point in time. Feed these to the engine in order to
# simulate a timeline (e.g. for your demo video / live walkthrough).


def _make_jatin_hazard(hazard_type, hazard_severity=0, distance_m=None):
    """Convert internal scenario hazard params into Jatin's real JSON format."""
    _SEV_MAP = [(80, "Critical"), (55, "High"), (30, "Medium"), (0, "Low")]
    sev_str = next(label for threshold, label in _SEV_MAP if hazard_severity >= threshold)

    _TYPE_MAP = {
        "wet_road":    ("Road Damage", "Wet Road"),
        "sharp_curve": ("Road Damage", "Sharp Curve"),
        "pothole":     ("Road Damage", "Pothole"),
        "pedestrian":  ("Pedestrian",  "Person"),
        "obstacle":    ("Vehicle",     "Car"),
        "vehicle":     ("Vehicle",     "Car"),
    }

    if hazard_type == "none":
        return {"module": "Road Hazard Detection", "status": "success",
                "timestamp": _now(), "hazard_count": 0, "hazards": []}

    h_type, h_sub = _TYPE_MAP.get(hazard_type, ("Road Damage", hazard_type.title()))
    return {
        "module": "Road Hazard Detection",
        "status": "success",
        "timestamp": _now(),
        "hazard_count": 1,
        "hazards": [{
            "type": h_type,
            "sub_type": h_sub,
            "confidence": 0.90,
            "distance": distance_m if distance_m is not None else 20.0,
            "severity": sev_str,
            "bbox": {"x1": 0, "y1": 0, "x2": 100, "y2": 100},
        }],
    }

def _make_bhuvi(fatigue_score, distraction_score):
    """Build a Bhuvi-format driver monitoring response for scripted scenarios."""
    phone_use = distraction_score > 85
    return {
        "timestamp": _now(),
        "face_detected": True,
        "fatigue_score": fatigue_score,
        "distraction_score": distraction_score,
        "behavior_category": "fatigued" if fatigue_score > 60 else "normal",
        "confidence_score": 0.92,
        "raw_signals": {
            "ear": 0.20 if fatigue_score > 70 else 0.28,
            "eye_closure_duration_sec": 0.4 if fatigue_score > 70 else 0.0,
            "blink_rate_per_min": 10 if fatigue_score > 50 else 15,
            "yawn_detected": fatigue_score > 60,
            "yawn_count_last_60s": max(0, (fatigue_score - 40) // 15),
            "looking_away": distraction_score > 60,
            "phone_use_detected": phone_use,
            "phone_confidence": 0.91 if phone_use else 0.0,
            "head_pose": {"pitch_deg": 2.0, "yaw_deg": -3.0, "roll_deg": 0.0},
        },
    }


def _make_divyam(brake_wear_pct, speed_kmh=60):
    """Build a Divyam-format OBD response for scripted scenarios."""
    brake_health = max(0, 100 - brake_wear_pct)
    return {
        "timestamp": _now(),
        "scenario": "normal",
        "engine_on": True,
        "obd": {
            "speed_kmh": speed_kmh,
            "rpm": int(1500 + speed_kmh * 20),
            "gear": 3,
            "throttle_pct": 10.0,
            "battery_voltage": 13.8,
            "coolant_temp_c": 88.0,
            "fuel_level_pct": 60.0,
            "engine_load_pct": 35,
            "dtc_codes": [],
        },
        "telemetry": {
            "brake_wear_pct": brake_wear_pct,
            "tire_pressure_psi": 34.0,
            "steering_angle_deg": 5.0,
            "acceleration_ms2": 0.1,
            "brake_pct": 0.0,
            "odometer_km": 45000,
            "trip_km": 10.0,
            "engine_on_sec": 600,
        },
        "health": {
            "overall": brake_health,
            "brake": brake_health,
            "battery": 91,
            "coolant": 100,
            "tire": 100,
            "fuel": 78,
            "battery_capacity": 100,
        },
        "alerts": {
            "brake_critical":    brake_health < 30,
            "battery_low":       False,
            "overheating":       False,
            "tire_pressure_low": False,
            "fuel_low":          False,
            "fuel_critical":     False,
            "suspension_spike":  False,
            "dtc_active":        False,
            "dtc_codes":         [],
        },
    }


def _tick(fatigue_score, distraction_score, brake_wear_pct, hazard_type,
          hazard_severity=0, distance_m=None, speed_kmh=60):
    return {
        # Bhuvi's format: one JSON covers both fatigue + distraction
        "fatigue_module": _make_bhuvi(fatigue_score, distraction_score),
        "distraction_module": _make_bhuvi(fatigue_score, distraction_score),
        # Divyam's nested format
        "obd_module": _make_divyam(brake_wear_pct, speed_kmh),
        "road_hazard_module": _make_jatin_hazard(hazard_type, hazard_severity, distance_m),
    }


# SCENARIO A: "The doc's rainfall example"
# Driver Fatigue + Brake Wear + Low Road Friction + Upcoming Sharp Curve
# -> should escalate to a HIGH risk, multi-factor recommendation.
RAINFALL_SCENARIO = [
    # t0: normal driving, nothing wrong yet
    _tick(fatigue_score=20, distraction_score=10, brake_wear_pct=15,
          hazard_type="none", speed_kmh=60),

    # t1: fatigue starts creeping up
    _tick(fatigue_score=55, distraction_score=15, brake_wear_pct=15,
          hazard_type="none", speed_kmh=60),

    # t2: rain starts -> wet road detected
    _tick(fatigue_score=60, distraction_score=15, brake_wear_pct=15,
          hazard_type="wet_road", hazard_severity=50, distance_m=None, speed_kmh=58),

    # t3: brake wear also flagged (independent system) + fatigue still high
    _tick(fatigue_score=65, distraction_score=20, brake_wear_pct=72,
          hazard_type="wet_road", hazard_severity=55, distance_m=None, speed_kmh=58),

    # t4: sharp curve ahead, close distance -> this is the compounding moment
    _tick(fatigue_score=68, distraction_score=20, brake_wear_pct=72,
          hazard_type="sharp_curve", hazard_severity=70, distance_m=40, speed_kmh=58),
]


# SCENARIO B: Distraction-led risk (phone usage near an obstacle)
DISTRACTION_SCENARIO = [
    _tick(fatigue_score=15, distraction_score=20, brake_wear_pct=10,
          hazard_type="none", speed_kmh=45),
    _tick(fatigue_score=15, distraction_score=88, brake_wear_pct=10,
          hazard_type="none", speed_kmh=45),
    _tick(fatigue_score=15, distraction_score=90, brake_wear_pct=10,
          hazard_type="pedestrian", hazard_severity=80, distance_m=25, speed_kmh=45),
]


# SCENARIO C: All-clear baseline (sanity check that engine doesn't cry wolf)
BASELINE_SCENARIO = [
    _tick(fatigue_score=10, distraction_score=5, brake_wear_pct=20,
          hazard_type="none", speed_kmh=70),
    _tick(fatigue_score=12, distraction_score=8, brake_wear_pct=20,
          hazard_type="none", speed_kmh=70),
]


SCENARIOS = {
    "rainfall": RAINFALL_SCENARIO,
    "distraction": DISTRACTION_SCENARIO,
    "baseline": BASELINE_SCENARIO,
}


if __name__ == "__main__":
    import json

    print("=== Random tick ===")
    print(json.dumps(random_tick(), indent=2))

    print("\n=== Rainfall scenario (first tick) ===")
    print(json.dumps(RAINFALL_SCENARIO[0], indent=2))