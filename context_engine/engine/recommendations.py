"""
VIGYAAN Context Reasoning Engine - Recommendations Layer
----------------------------------------------------------
Maps the output of rules.py (risk score, level, contributing factors,
override) to human-readable, actionable recommendations.

Design decisions:
- Factor-specific actions: each active factor produces its own targeted
  action (fatigue -> rest stop, wet road -> reduce speed, brake wear ->
  increase following distance, etc.)
- Grouped under one overall recommendation so the driver gets ONE clear
  primary instruction, with supporting specifics below it.
- Severity-aware: the same factor produces different urgency at MEDIUM vs
  HIGH (e.g. "consider reducing speed" vs "reduce speed immediately")
- Override-aware: override triggers get their own immediate action at the
  top, before factor-specific actions.

The function signature is stable - only this file's internals should need
tuning. Nothing in fusion.py or rules.py needs to change if you add new
factor types or refine recommendation wording here.
"""

# ─── Speed recommendations by risk level ────────────────────────────────────
_SPEED_ADVICE = {
    "LOW":    None,
    "MEDIUM": "Consider reducing speed by 10–15 km/h.",
    "HIGH":   "Reduce speed immediately. Do not exceed 50 km/h.",
}

# ─── Factor-specific actions ─────────────────────────────────────────────────
# Each entry: factor label fragment (matched via substring) -> (MEDIUM action, HIGH action)
_FACTOR_ACTIONS = {
    "fatigue": (
        "Take a short break at the next safe opportunity.",
        "Stop driving. Severe fatigue detected — rest immediately.",
    ),
    "distraction": (
        "Refocus attention on the road. Minimise in-vehicle distractions.",
        "Eyes on the road — distraction risk is critically high.",
    ),
    "phone": (
        "Put the phone down immediately.",
        "Put the phone down immediately. This is a safety override.",
    ),
    "brake wear": (
        "Increase following distance. Brakes may respond slowly.",
        "Increase following distance significantly. Brake wear is high — service required.",
    ),
    "vehicle health": (
        "Monitor vehicle health. Schedule a service check soon.",
        "Vehicle health concern detected. Avoid aggressive driving.",
    ),
    "wet_road": (
        "Road is wet. Increase following distance and reduce speed gently.",
        "Wet road conditions. Brake early, steer smoothly, avoid sudden manoeuvres.",
    ),
    "pothole": (
        "Pothole ahead. Reduce speed and steer carefully.",
        "Severe pothole detected. Slow down immediately.",
    ),
    "sharp_curve": (
        "Sharp curve ahead. Reduce speed before entering the bend.",
        "Sharp curve approaching. Reduce speed immediately and do not brake mid-curve.",
    ),
    "obstacle": (
        "Obstacle detected ahead. Prepare to slow down or steer around.",
        "Imminent obstacle. Brake now if safe to do so.",
    ),
    "pedestrian": (
        "Pedestrian detected nearby. Slow down and be prepared to stop.",
        "Pedestrian very close. Reduce speed immediately and yield.",
    ),
    "imminent hazard": (
        "Hazard very close. Slow down and proceed with extreme caution.",
        "Imminent hazard detected. Brake and steer to safety immediately.",
    ),
    "wildlife": (
        "Wildlife on or near road. Slow down and be ready to stop.",
        "Wildlife hazard. Reduce speed immediately.",
    ),
    "low_visibility": (
        "Low visibility conditions. Reduce speed and use appropriate lights.",
        "Severe visibility reduction. Slow down significantly and use hazard lights if needed.",
    ),
}


def get_recommendations(risk_result, normalized):
    """
    Args:
        risk_result (dict): output of rules.compute_compounded_risk(), containing:
            - overall_risk_score (float 0-100)
            - risk_level ("LOW" | "MEDIUM" | "HIGH")
            - contributing_factors (list of str)
            - override_triggered (str or None)
        normalized (dict): the per-module normalized data from fusion.py,
            used to pull specific detail values (e.g. brake_wear_pct) for
            more precise wording.

    Returns:
        dict: {
            "summary":          str   - one primary instruction
            "factor_actions":   list  - factor-specific targeted actions
            "speed_advice":     str or None
            "urgency":          "NONE" | "CAUTION" | "WARNING" | "CRITICAL"
        }
    """
    level = risk_result.get("risk_level", "LOW")
    score = risk_result.get("overall_risk_score", 0)
    factors = risk_result.get("contributing_factors", [])
    override = risk_result.get("override_triggered")

    urgency = _urgency(level, score)
    summary = _build_summary(level, override, factors)
    factor_actions = _build_factor_actions(factors, level, normalized)
    speed_advice = _SPEED_ADVICE.get(level)

    return {
        "summary": summary,
        "factor_actions": factor_actions,
        "speed_advice": speed_advice,
        "urgency": urgency,
    }


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _urgency(level, score):
    if level == "LOW":
        return "NONE"
    if level == "MEDIUM":
        return "CAUTION"
    # HIGH - differentiate very high scores
    if score >= 80:
        return "CRITICAL"
    return "WARNING"


def _build_summary(level, override, factors):
    if level == "LOW":
        return "All systems normal. No action required."

    if override:
        # Override fires: lead with the override's direct instruction
        if "phone" in override.lower():
            return "STOP using your phone. Pull over if needed."
        if "fatigue" in override.lower():
            return "Severe fatigue detected. Stop driving at the earliest safe opportunity."
        if "imminent" in override.lower():
            return "Imminent hazard ahead. Slow down and prepare to stop."

    # No override — build summary from risk level + factor count
    factor_count = len(factors)
    if level == "MEDIUM":
        if factor_count == 1:
            return f"Caution: {factors[0]}. Adjust driving behaviour."
        return f"Multiple risk factors active ({factor_count}). Exercise caution and reduce speed."

    # HIGH, no override
    if factor_count >= 3:
        return "CRITICAL: Multiple simultaneous risk factors. Reduce speed immediately and prepare to stop."
    if factor_count == 2:
        return "HIGH RISK: Two co-occurring risk factors. Slow down and increase following distance now."
    return "HIGH RISK: Immediate attention required. Reduce speed and stay alert."


def _build_factor_actions(factors, level, normalized):
    """
    For each contributing factor, find the best matching action from
    _FACTOR_ACTIONS and return the MEDIUM or HIGH variant depending on level.
    """
    actions = []
    seen = set()   # avoid duplicate actions if two factors map to the same advice

    for factor in factors:
        factor_lower = factor.lower()
        matched = False

        for keyword, (medium_action, high_action) in _FACTOR_ACTIONS.items():
            if keyword in factor_lower:
                action = high_action if level == "HIGH" else medium_action

                # Personalise brake wear action with actual % if available
                if keyword == "brake wear":
                    obd = normalized.get("obd_module", {})
                    pct = obd.get("details", {}).get("brake_wear_pct")
                    if pct is not None:
                        action = action.replace("Brake wear is high", f"Brake wear is at {int(pct)}%")

                if action not in seen:
                    actions.append({"factor": factor, "action": action})
                    seen.add(action)
                matched = True
                break

        if not matched:
            # Fallback for unknown factor labels
            fallback = f"Risk factor detected: {factor}. Exercise caution."
            if fallback not in seen:
                actions.append({"factor": factor, "action": fallback})
                seen.add(fallback)

    return actions


if __name__ == "__main__":
    # Quick standalone test — does not depend on fusion.py or rules.py
    import json

    sample_risk_result = {
        "overall_risk_score": 74.3,
        "risk_level": "HIGH",
        "contributing_factors": ["Driver fatigue", "Brake wear", "Road hazard: sharp_curve"],
        "override_triggered": None,
    }
    sample_normalized = {
        "obd_module": {
            "valid": True,
            "concern_score": 55,
            "details": {"brake_wear_pct": 72},
        }
    }

    result = get_recommendations(sample_risk_result, sample_normalized)
    print(json.dumps(result, indent=2))