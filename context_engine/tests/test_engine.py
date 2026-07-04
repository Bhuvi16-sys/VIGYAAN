"""
VIGYAAN Context Engine - Test Suite
-------------------------------------
Validates the engine's behaviour against known scenarios.
These are NOT unit tests of every internal function — they're
behavioural tests: given this input, does the engine produce
the right level, urgency, and actions?

Run from context_engine/:
    python -m tests.test_engine
    or: python tests/test_engine.py

Tests are intentionally readable over terse — they double as
documentation of expected engine behaviour.
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import compute_context_risk
from mock_data.generator import (
    RAINFALL_SCENARIO,
    DISTRACTION_SCENARIO,
    BASELINE_SCENARIO,
    random_tick,
)

# ─── Test helpers ─────────────────────────────────────────────────────────────

_passed = 0
_failed = 0

def check(label, condition, detail=""):
    global _passed, _failed
    if condition:
        print(f"  ✓  {label}")
        _passed += 1
    else:
        print(f"  ✗  FAIL: {label}" + (f" | {detail}" if detail else ""))
        _failed += 1

def section(name):
    print(f"\n{'─'*60}")
    print(f"  {name}")
    print(f"{'─'*60}")

# ─── Tests ────────────────────────────────────────────────────────────────────

def test_baseline():
    section("Baseline scenario — no false positives")
    for i, tick in enumerate(BASELINE_SCENARIO):
        r = compute_context_risk(tick)
        check(
            f"t{i}: risk_level is LOW (score={r['overall_risk_score']})",
            r["risk_level"] == "LOW",
            f"got {r['risk_level']}",
        )
        check(
            f"t{i}: no contributing factors",
            len(r["contributing_factors"]) == 0,
            f"got {r['contributing_factors']}",
        )
        check(
            f"t{i}: urgency is NONE",
            r["urgency"] == "NONE",
            f"got {r['urgency']}",
        )


def test_rainfall_escalation():
    section("Rainfall scenario — correct escalation from LOW to HIGH")
    results = [compute_context_risk(tick) for tick in RAINFALL_SCENARIO]

    # t0 and t1: should stay LOW (fatigue not yet crossing active threshold alone)
    check("t0: LOW", results[0]["risk_level"] == "LOW", f"got {results[0]['risk_level']}")

    # t2: MEDIUM — fatigue + wet road
    check("t2: MEDIUM", results[2]["risk_level"] == "MEDIUM", f"got {results[2]['risk_level']}")
    check("t2: 2 contributing factors", len(results[2]["contributing_factors"]) == 2,
          f"got {results[2]['contributing_factors']}")
    check("t2: speed advice present", results[2]["recommendations"]["speed_advice"] is not None)

    # t3: HIGH — fatigue + brake wear + wet road (3 compounding factors)
    check("t3: HIGH", results[3]["risk_level"] == "HIGH", f"got {results[3]['risk_level']}")
    check("t3: score > 65", results[3]["overall_risk_score"] > 65,
          f"got {results[3]['overall_risk_score']}")
    check("t3: 3 contributing factors", len(results[3]["contributing_factors"]) == 3,
          f"got {results[3]['contributing_factors']}")
    check("t3: brake wear action mentions percentage",
          any("72%" in fa["action"] for fa in results[3]["recommendations"]["factor_actions"]),
          "brake wear % not personalised in action text")

    # t4: HIGH — still HIGH with sharp curve replacing wet road
    check("t4: still HIGH", results[4]["risk_level"] == "HIGH", f"got {results[4]['risk_level']}")
    check("t4: sharp_curve action present",
          any("curve" in fa["action"].lower() for fa in results[4]["recommendations"]["factor_actions"]),
          f"got {[fa['action'] for fa in results[4]['recommendations']['factor_actions']]}")

    # Monotonic escalation check: t0 < t2 < t3
    check("scores escalate: t0 < t2 < t3",
          results[0]["overall_risk_score"] < results[2]["overall_risk_score"] < results[3]["overall_risk_score"],
          f"scores: {[r['overall_risk_score'] for r in results]}")


def test_distraction_override():
    section("Distraction scenario — phone usage override fires correctly")
    results = [compute_context_risk(tick) for tick in DISTRACTION_SCENARIO]

    check("t0: LOW baseline", results[0]["risk_level"] == "LOW")

    # t1: phone usage alone -> override fires -> HIGH
    check("t1: HIGH via override", results[1]["risk_level"] == "HIGH",
          f"got {results[1]['risk_level']}")
    check("t1: override_triggered is set", results[1]["override_triggered"] is not None,
          f"got {results[1]['override_triggered']}")
    check("t1: summary mentions phone",
          "phone" in results[1]["recommendations"]["summary"].lower(),
          f"got: {results[1]['recommendations']['summary']}")

    # t2: phone + pedestrian -> score should be >= t1 (override + compound)
    check("t2: score >= t1 score (override + compound)",
          results[2]["overall_risk_score"] >= results[1]["overall_risk_score"],
          f"t1={results[1]['overall_risk_score']}, t2={results[2]['overall_risk_score']}")
    check("t2: pedestrian action present",
          any("pedestrian" in fa["action"].lower() for fa in results[2]["recommendations"]["factor_actions"]),
          f"got {[fa['action'] for fa in results[2]['recommendations']['factor_actions']]}")


def test_missing_modules():
    section("Resilience — engine handles missing/None modules gracefully")
    # Only fatigue present, everything else missing
    partial_tick = {
        "fatigue_module": {
            "fatigue_score": 80,
            "eye_closure_detected": True,
            "yawn_count_last_minute": 3,
            "face_detected": True,
        }
    }
    r = compute_context_risk(partial_tick)
    check("partial tick: no exception raised", True)  # if we got here, no crash
    check("partial tick: module_status shows 3 invalid modules",
          sum(1 for v in r["module_status"].values() if not v) == 3,
          f"got module_status={r['module_status']}")
    check("partial tick: returns a risk_level",
          r["risk_level"] in ("LOW", "MEDIUM", "HIGH"))


def test_face_not_detected():
    section("Fatigue invalidated when face not detected")
    tick = {
        "fatigue_module": {
            "fatigue_score": 95,        # would be HIGH if valid
            "face_detected": False,     # but face not visible -> invalid
        },
        "distraction_module": {"distraction_score": 5, "confidence": 0.9},
        "obd_module": {"brake_wear_pct": 10, "battery_health_pct": 90, "coolant_temp_c": 88},
        "road_hazard_module": {"hazard_detected": False, "hazard_type": "none", "severity": 0},
    }
    r = compute_context_risk(tick)
    check("face_not_detected: fatigue module marked invalid",
          not r["module_status"]["fatigue_module"],
          f"got module_status={r['module_status']}")
    check("face_not_detected: risk stays LOW despite high raw fatigue score",
          r["risk_level"] == "LOW",
          f"got {r['risk_level']} with score {r['overall_risk_score']}")


def test_random_ticks_dont_crash():
    section("Smoke test — 20 random ticks produce valid output shapes")
    for i in range(20):
        r = compute_context_risk(random_tick())
        check(f"random tick {i}: valid risk_level",
              r["risk_level"] in ("LOW", "MEDIUM", "HIGH"))
        check(f"random tick {i}: score in 0-100",
              0 <= r["overall_risk_score"] <= 100,
              f"got {r['overall_risk_score']}")
        check(f"random tick {i}: recommendations dict present",
              isinstance(r["recommendations"], dict))


# ─── Runner ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\nVIGYAAN Context Engine — Test Suite")
    print("=" * 60)

    test_baseline()
    test_rainfall_escalation()
    test_distraction_override()
    test_missing_modules()
    test_face_not_detected()
    test_random_ticks_dont_crash()

    print(f"\n{'='*60}")
    print(f"  Results: {_passed} passed, {_failed} failed")
    print(f"{'='*60}\n")

    sys.exit(0 if _failed == 0 else 1)