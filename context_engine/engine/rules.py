"""
VIGYAAN Context Reasoning Engine - Rules / Compounding Layer
----------------------------------------------------------------
This is the heart of the "context reasoning" pitch: it's the difference
between four separate alerts and one intelligent assessment. Logic has
three layers, applied in order:

  1. HARD OVERRIDES - a short list of single signals so severe they force
     HIGH risk regardless of anything else (e.g. phone usage while driving).
     Without this, a multiplicative-only model can under-react to a lone
     severe signal, since it has nothing else to multiply against.

  2. BASE SCORE - weighted average of each valid module's concern_score.
     Same idea as a simple fusion, on its own.

  3. MULTIPLICATIVE COMPOUNDING - for every ADDITIONAL module beyond the
     first that is independently "active" (concern_score >= ACTIVE_THRESHOLD),
     the base score gets boosted by a multiplier. This is what captures the
     project's core example: fatigue + brake wear + wet road + sharp curve
     should read as meaningfully MORE dangerous than any one of those alone,
     not just their average.

The function signature is the stable contract fusion.py depends on - only
the internals here should need tuning before submission.
"""

# Relative importance of each module in the base (pre-compounding) score.
_WEIGHTS = {
    "fatigue_module": 0.30,
    "distraction_module": 0.25,
    "obd_module": 0.20,
    "road_hazard_module": 0.25,
}

# A module counts as "actively risky" (eligible to compound with others)
# once its concern_score crosses this line.
_ACTIVE_THRESHOLD = 35

# Multiplier applied to the base score per ADDITIONAL active module beyond
# the first. E.g. 2 active modules -> base * 1.25, 3 active -> base * 1.50.
# Tune this constant if the demo scenarios feel too aggressive/too mild.
_COMPOUND_STEP = 0.25
_MAX_COMPOUND_MULTIPLIER = 2.0  # safety cap so scores can't run away past this

_LOW_MEDIUM_THRESHOLD = 35
_MEDIUM_HIGH_THRESHOLD = 65


def compute_compounded_risk(normalized):
    """
    Args:
        normalized (dict): output of the _normalize_* functions in fusion.py,
            keyed by module name, each containing at least 'concern_score',
            'valid', and 'details'.

    Returns:
        dict: {
            "overall_risk_score": 0-100,
            "risk_level": "LOW" | "MEDIUM" | "HIGH",
            "contributing_factors": [str, ...],
            "override_triggered": str or None   # which override fired, if any
        }
    """
    # --- Layer 1: hard overrides -----------------------------------------
    override_reason = _check_hard_overrides(normalized)

    # --- Layer 2: base weighted score + figure out which modules are "active"
    weighted_sum = 0.0
    weight_total = 0.0
    active_modules = []
    contributing_factors = []

    for module_name, weight in _WEIGHTS.items():
        module_data = normalized.get(module_name, {})
        if not module_data.get("valid", False):
            continue  # skip modules with no/invalid data, don't treat as zero risk

        score = module_data.get("concern_score", 0)
        weighted_sum += score * weight
        weight_total += weight

        if score >= _ACTIVE_THRESHOLD:
            active_modules.append(module_name)
            contributing_factors.append(_describe_factor(module_name, module_data))

    base_score = (weighted_sum / weight_total) if weight_total > 0 else 0

    # --- Layer 3: multiplicative compounding ------------------------------
    extra_active = max(0, len(active_modules) - 1)
    multiplier = min(1 + (extra_active * _COMPOUND_STEP), _MAX_COMPOUND_MULTIPLIER)
    compounded_score = base_score * multiplier

    # --- Apply override (if any) on top of everything else -----------------
    # Override + compound: both paths run independently, whichever produces
    # the higher score wins. This means phone usage alone = at least 66,
    # but phone usage + pedestrian at 20m compounds even higher than that.
    if override_reason:
        override_floor = _MEDIUM_HIGH_THRESHOLD + 1   # guarantees HIGH
        overall_score = max(compounded_score, override_floor)
        if override_reason not in contributing_factors:
            contributing_factors.insert(0, override_reason)
    else:
        overall_score = compounded_score

    overall_score = round(_clamp(overall_score), 1)

    if overall_score >= _MEDIUM_HIGH_THRESHOLD:
        risk_level = "HIGH"
    elif overall_score >= _LOW_MEDIUM_THRESHOLD:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return {
        "overall_risk_score": overall_score,
        "risk_level": risk_level,
        "contributing_factors": contributing_factors,
        "override_triggered": override_reason,
    }


# ---------------------------------------------------------------------------
# Hard overrides - severe single signals that force HIGH on their own
# ---------------------------------------------------------------------------

def _check_hard_overrides(normalized):
    """
    Returns a short human-readable reason string if a hard override fires,
    else None. Keep this list SHORT and genuinely severe - if everything
    becomes an override, the compounding logic above becomes pointless.
    """
    fatigue = normalized.get("fatigue_module", {})
    distraction = normalized.get("distraction_module", {})
    hazard = normalized.get("road_hazard_module", {})

    if distraction.get("valid") and distraction.get("details", {}).get("phone_usage_detected"):
        return "Phone usage detected"

    if fatigue.get("valid") and fatigue.get("details", {}).get("eye_closure_detected") \
            and fatigue.get("concern_score", 0) >= 60:
        return "Severe fatigue (eyes closed)"

    if hazard.get("valid"):
        details = hazard.get("details", {})
        distance_m = details.get("distance_m")
        # severity arrives as Jatin's string ("Critical","High","Medium","Low")
        # or as a numeric score from mock data — handle both
        severity_raw = details.get("severity", "low")
        severity_is_critical = (
            str(severity_raw).lower() == "critical"
            or (isinstance(severity_raw, (int, float)) and severity_raw >= 80)
        )
        if severity_is_critical and distance_m is not None and distance_m <= 20:
            return f"Imminent hazard: {details.get('hazard_type', 'unknown')}"

    return None


def _clamp(value, lo=0, hi=100):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return lo


def _describe_factor(module_name, module_data):
    """Produce a short human-readable label for a contributing factor."""
    details = module_data.get("details", {})

    if module_name == "fatigue_module":
        return "Driver fatigue"
    if module_name == "distraction_module":
        if details.get("phone_usage_detected"):
            return "Phone usage detected"
        return "Driver distraction"
    if module_name == "obd_module":
        if details.get("brake_wear_pct", 0) >= 50:
            return "Brake wear"
        return "Vehicle health concern"
    if module_name == "road_hazard_module":
        all_types = details.get("all_hazard_types")
        if all_types and len(all_types) > 1:
            # List every distinct hazard type detected in this frame
            types_str = ", ".join(all_types)
            count = details.get("hazard_count", len(all_types))
            return f"Road hazards ({count} detected): {types_str}"
        # Single hazard type
        hazard_type = details.get("hazard_type", "hazard")
        sub = details.get("hazard_sub_type", "")
        label = f"{hazard_type} ({sub})" if sub and sub.lower() not in hazard_type else hazard_type
        return f"Road hazard: {label}"

    return module_name