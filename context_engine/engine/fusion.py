"""
VIGYAAN Context Reasoning Engine - Fusion Layer
--------------------------------------------------
This module's ONLY job: take one "tick" (a dict containing the latest
reading from all 4 modules, shaped per schema/input_schema.json) and:

  1. Validate / extract each module's relevant signals
  2. Normalize them into a consistent per-module "concern score" (0-100)
  3. Hand the normalized signals to rules.py, which applies the actual
     compounding/co-occurrence risk logic
  4. Return a single structured result: overall risk score + contributing
     factors + which modules were missing/stale

It deliberately does NOT decide what to recommend (see recommendations.py)
and does NOT contain the weighting/compounding math itself (see rules.py).
Keeping this layer thin means scoring tweaks never risk breaking input
handling, and vice versa.
"""

from datetime import datetime, timezone

from .rules import compute_compounded_risk
from .recommendations import get_recommendations


# ---------------------------------------------------------------------------
# Per-module normalization
# ---------------------------------------------------------------------------
# Each function below takes that module's raw dict (or None if missing) and
# returns a small, consistent structure:
#   {
#       "concern_score": 0-100,   # how worrying is this module's reading
#       "valid": bool,            # False if data missing/stale/unreliable
#       "details": {...}          # key raw facts worth surfacing later
#   }
# This is the only place that needs to change if a teammate's actual field
# names/ranges differ from our placeholder schema.

def _normalize_fatigue(data):
    """
    Handles Bhuvi's actual driver_monitoring module response.
    Key differences from placeholder:
      - face_detected=False -> fatigue_score=-1, raw_signals=null
      - eye_closure_detected must be derived from raw_signals.eye_closure_duration_sec
      - yawn count is raw_signals.yawn_count_last_60s (not yawn_count_last_minute)
      - confidence is top-level confidence_score (shared with distraction)
    """
    if not data:
        return {"concern_score": 0, "valid": False, "details": {}}

    face_detected = data.get("face_detected", True)
    if not face_detected:
        return {"concern_score": 0, "valid": False,
                "details": {"reason": "face_not_detected"}}

    score = data.get("fatigue_score", 0)
    # Bhuvi sends -1 when face not detected — guard against it reaching here
    if score < 0:
        return {"concern_score": 0, "valid": False,
                "details": {"reason": "invalid_score"}}

    raw = data.get("raw_signals") or {}
    # Derive eye_closure from duration (>0 sec means currently closed)
    eye_closure = raw.get("eye_closure_duration_sec", 0) > 0

    return {
        "concern_score": _clamp(score),
        "valid": True,
        "details": {
            "eye_closure_detected":  eye_closure,
            "yawn_count_last_minute": raw.get("yawn_count_last_60s", 0),
            "ear":                   raw.get("ear"),           # for dashboard
            "blink_rate_per_min":    raw.get("blink_rate_per_min"),
        },
    }


def _normalize_distraction(data):
    """
    Handles Bhuvi's module (same JSON as fatigue — both scores in one response).
    Key differences from placeholder:
      - phone_use_detected (not phone_usage_detected)
      - looking_away is raw_signals.looking_away (not looking_away_from_road)
      - confidence is top-level confidence_score
      - If face_detected=False or score=-1, mark invalid
    """
    if not data:
        return {"concern_score": 0, "valid": False, "details": {}}

    if not data.get("face_detected", True):
        return {"concern_score": 0, "valid": False,
                "details": {"reason": "face_not_detected"}}

    score = data.get("distraction_score", 0)
    if score < 0:
        return {"concern_score": 0, "valid": False,
                "details": {"reason": "invalid_score"}}

    confidence = data.get("confidence_score", 1.0)
    adjusted_score = score * confidence

    raw = data.get("raw_signals") or {}
    phone_detected = raw.get("phone_use_detected", False)
    looking_away   = raw.get("looking_away", False)

    return {
        "concern_score": _clamp(adjusted_score),
        "valid": True,
        "details": {
            "phone_usage_detected":   phone_detected,   # key name rules.py checks
            "looking_away_from_road": looking_away,
            "confidence":             confidence,
            "head_pose":              raw.get("head_pose"),  # for dashboard
        },
    }


def _normalize_obd(data):
    """
    Handles Divyam's actual obd_telemetry module response.
    Key differences from placeholder:
      - Fields are NESTED under obd{}, telemetry{}, health{}, alerts{}
      - brake_wear_pct is in telemetry (not top-level)
      - battery health is health.battery (a 0-100 health score, not voltage)
      - coolant_temp_c is in obd (not top-level)
      - health.overall gives a pre-computed composite vehicle health score
      - alerts{} block has pre-computed critical flags we use directly
    Scoring uses (100 - health score) so a healthy vehicle = low concern.
    """
    if not data:
        return {"concern_score": 0, "valid": False, "details": {}}

    obd      = data.get("obd", {})
    telem    = data.get("telemetry", {})
    health   = data.get("health", {})
    alerts   = data.get("alerts", {})

    # Pull key signals from their actual nested locations
    brake_wear    = telem.get("brake_wear_pct",   0)
    battery_health= health.get("battery",         100)   # 0-100 health score
    coolant_temp  = obd.get("coolant_temp_c",     90)
    overall_health= health.get("overall",         100)
    dtc_codes     = obd.get("dtc_codes",          [])

    # Convert health scores (high = good) to concern scores (high = bad)
    brake_concern   = _clamp(100 - health.get("brake",   100))
    battery_concern = _clamp(100 - battery_health)
    temp_concern    = _clamp((coolant_temp - 95) * 4)  # matters above ~95°C
    overall_concern = _clamp(100 - overall_health)

    # Weighted blend — brake most critical, battery secondary, overall as floor
    concern_score = (
        brake_concern   * 0.45
        + battery_concern * 0.20
        + temp_concern    * 0.15
        + overall_concern * 0.20
    )

    # Divyam's pre-computed alert flags: boost score if critical alert active
    if alerts.get("brake_critical"):
        concern_score = max(concern_score, 80)
    if alerts.get("overheating"):
        concern_score = max(concern_score, 70)
    if alerts.get("battery_low"):
        concern_score = max(concern_score, 55)

    return {
        "concern_score": _clamp(concern_score),
        "valid": True,
        "details": {
            "brake_wear_pct":    brake_wear,
            "battery_health_pct":battery_health,
            "coolant_temp_c":    coolant_temp,
            "overall_health":    overall_health,
            "dtc_codes":         dtc_codes,
            # Pass alert flags through so recommendations.py can be specific
            "brake_critical":    alerts.get("brake_critical", False),
            "overheating":       alerts.get("overheating",    False),
            "battery_low":       alerts.get("battery_low",    False),
            "tire_pressure_low": alerts.get("tire_pressure_low", False),
        },
    }


def _normalize_hazard(data):
    """
    Handles Jatin's actual road_hazard module response format:

        {
          "module": "Road Hazard Detection",
          "status": "success",
          "timestamp": "...",
          "hazard_count": N,
          "hazards": [
            {
              "type":       "Vehicle" | "Pedestrian" | "Road Damage",
              "sub_type":   "Car" | "Truck" | "Motorcycle" | "Bus" |
                            "Person" | "Pothole",
              "confidence": 0.0 – 1.0,
              "distance":   float  (metres from camera),
              "severity":   "Critical" | "High" | "Medium" | "Low",
              "bbox":       { x1, y1, x2, y2 }   (ignored for scoring)
            }, ...
          ]
        }

    Strategy: WORST CASE WINS for the concern score (most dangerous
    single hazard drives the number), but ALL detected types are
    surfaced in details.all_hazard_types so the dashboard and
    contributing_factors can list every threat present.

    Crowd bonus: 10 vehicles at an intersection is worse than 1, even
    if no single object is "Critical" — capped at +15 to avoid runaway.
    """
    if not data:
        return {"concern_score": 0, "valid": False, "details": {}}

    # Accept "success" or missing status; reject explicit failure
    status = data.get("status", "success")
    if status not in ("success", "ok"):
        return {"concern_score": 0, "valid": False,
                "details": {"reason": f"module status: {status}"}}

    hazards = data.get("hazards", [])
    hazard_count = data.get("hazard_count", len(hazards))

    if not hazards or hazard_count == 0:
        return {
            "concern_score": 0, "valid": True,
            "details": {"hazard_type": "none", "hazard_count": 0,
                        "all_hazard_types": []},
        }

    # ── severity string → base numeric score ──────────────────────────────
    _SEVERITY_MAP = {
        "critical": 90,
        "high":     72,
        "medium":   48,
        "low":      22,
    }

    # ── readable label for each hazard ────────────────────────────────────
    def _label(h):
        h_type = h.get("type", "").lower()
        sub    = h.get("sub_type", "").lower()
        # Road Damage sub_types: Pothole / Wet Road / Sharp Curve — keep distinct
        if "road damage" in h_type:
            if "pothole" in sub:
                return "pothole"
            if "wet" in sub:
                return "wet_road"
            if "sharp" in sub or "curve" in sub:
                return "sharp curve"
            return sub or "road damage"
        if "pedestrian" in h_type or sub == "person":
            return "pedestrian"
        if "vehicle" in h_type:
            return f"vehicle ({sub})" if sub else "vehicle"
        return h_type or "obstacle"

    # ── per-hazard danger score ────────────────────────────────────────────
    def _danger(h):
        base       = _SEVERITY_MAP.get(h.get("severity", "low").lower(), 22)
        distance_m = h.get("distance")
        confidence = h.get("confidence", 1.0)

        # Proximity boost: hazard at 5 m scores much higher than at 30 m.
        # Formula: 100 - 2*d clamps to 0–100, contributing up to 30% extra.
        if distance_m is not None and distance_m > 0:
            prox = _clamp(100 - distance_m * 2, lo=0, hi=100) / 100
            score = base * (0.7 + 0.3 * prox)
        else:
            score = base

        # Confidence penalty: scale down low-confidence detections slightly
        # (min factor 0.85 so even uncertain detections still register)
        return score * (0.85 + 0.15 * confidence)

    # ── pick worst hazard, collect all labels ─────────────────────────────
    worst       = max(hazards, key=_danger)
    worst_score = _danger(worst)

    # Unique labels for every detected hazard (order: worst first)
    sorted_hazards = sorted(hazards, key=_danger, reverse=True)
    all_types = list(dict.fromkeys(_label(h) for h in sorted_hazards))

    # Crowd bonus: each additional hazard adds +2, capped at +15
    crowd_bonus  = _clamp((hazard_count - 1) * 2, lo=0, hi=15)
    concern_score = _clamp(worst_score + crowd_bonus)

    return {
        "concern_score": concern_score,
        "valid": True,
        "details": {
            # worst-case hazard (drives the score)
            "hazard_type":     _label(worst),
            "hazard_sub_type": worst.get("sub_type", ""),
            "distance_m":      worst.get("distance"),
            "severity":        worst.get("severity", ""),
            "confidence":      worst.get("confidence", 1.0),
            # full picture (for dashboard + contributing_factors)
            "hazard_count":    hazard_count,
            "all_hazard_types": all_types,
        },
    }


def _clamp(value, lo=0, hi=100):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return lo


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_context_risk(tick):
    """
    Main entry point for the Context Reasoning Engine.

    Args:
        tick (dict): one snapshot with keys 'fatigue_module',
                     'distraction_module', 'obd_module', 'road_hazard_module'
                     (any may be missing/None if that module hasn't reported
                     yet - this is handled gracefully, not as an error).

    Returns:
        dict: {
            "timestamp": ISO 8601 string,
            "overall_risk_score": 0-100,
            "risk_level": "LOW" | "MEDIUM" | "HIGH",
            "contributing_factors": [str, ...],
            "module_status": {module_name: bool (valid/reporting), ...},
            "normalized": {module_name: {...}, ...}   # for debugging/dashboard
        }
    """
    fatigue = _normalize_fatigue(tick.get("fatigue_module"))
    distraction = _normalize_distraction(tick.get("distraction_module"))
    obd = _normalize_obd(tick.get("obd_module"))
    hazard = _normalize_hazard(tick.get("road_hazard_module"))

    normalized = {
        "fatigue_module": fatigue,
        "distraction_module": distraction,
        "obd_module": obd,
        "road_hazard_module": hazard,
    }

    # Delegate the actual weighting + compounding logic to rules.py
    risk_result = compute_compounded_risk(normalized)

    # Generate factor-specific grouped recommendations
    recommendations = get_recommendations(risk_result, normalized)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_risk_score": risk_result["overall_risk_score"],
        "risk_level": risk_result["risk_level"],
        "urgency": recommendations["urgency"],
        "contributing_factors": risk_result["contributing_factors"],
        "override_triggered": risk_result["override_triggered"],
        "recommendations": recommendations,
        "module_status": {name: data["valid"] for name, data in normalized.items()},
        "normalized": normalized,
    }


if __name__ == "__main__":
    # Quick manual smoke test using a hand-built tick (no dependency on
    # mock_data/generator.py here, to keep this file runnable standalone)
    import json

    sample_tick = {
        "fatigue_module": {
            "fatigue_score": 68, "eye_closure_detected": True,
            "yawn_count_last_minute": 2, "face_detected": True,
        },
        "distraction_module": {
            "distraction_score": 20, "looking_away_from_road": False,
            "phone_usage_detected": False, "confidence": 0.95,
        },
        "obd_module": {
            "brake_wear_pct": 72, "battery_health_pct": 88, "coolant_temp_c": 91,
        },
        "road_hazard_module": {
            "hazard_detected": True, "hazard_type": "sharp_curve",
            "severity": 70, "distance_m": 40,
        },
    }

    result = compute_context_risk(sample_tick)
    print(json.dumps(result, indent=2))