"""
VIGYAAN — Quick integration test
Run this BEFORE the full server to verify everything works.
Does NOT need a camera — tests OBD and module imports only.
"""

import sys
import time
import json

def test_imports():
    print("[1/4] Checking imports...")
    try:
        import cv2
        import mediapipe
        import flask
        import flask_cors
        import numpy
        print("      ✓ All packages installed")
        return True
    except ImportError as e:
        print(f"      ✗ Missing package: {e}")
        print("      Run: pip install -r requirements.txt")
        return False

def test_obd():
    print("[2/4] Testing OBD simulator...")
    try:
        sys.path.insert(0, ".")
        from modules.obd_telemetry.core.obd_simulator import OBDSimulator
        obd = OBDSimulator()
        obd.start()
        time.sleep(1.5)
        status = obd.get_status()
        obd.stop()

        assert "obd" in status,    "Missing obd key"
        assert "health" in status, "Missing health key"
        assert "alerts" in status, "Missing alerts key"
        speed = status["obd"]["speed_kmh"]
        assert 0 <= speed <= 150,  f"Speed out of range: {speed}"
        print(f"      ✓ OBD OK — speed={speed} km/h, health={status['health']['overall']}/100")
        return True
    except Exception as e:
        print(f"      ✗ OBD test failed: {e}")
        return False

def test_obd_scenarios():
    print("[3/4] Testing OBD scenario transitions...")
    try:
        from modules.obd_telemetry.core.obd_simulator import OBDSimulator
        obd = OBDSimulator(initial_scenario="normal")
        obd.start()
        time.sleep(0.5)

        for scenario in ["degraded", "critical", "normal"]:
            obd.set_scenario(scenario)
            time.sleep(1.5)
            s = obd.get_status()
            print(f"      ✓ Scenario '{scenario}' — brake health={s['health']['brake']}/100")

        obd.stop()
        return True
    except Exception as e:
        print(f"      ✗ Scenario test failed: {e}")
        return False

def test_payload_schema():
    print("[4/4] Validating JSON schema...")
    try:
        from modules.obd_telemetry.core.obd_simulator import OBDSimulator
        obd = OBDSimulator()
        obd.start()
        time.sleep(1)
        s = obd.get_status()
        obd.stop()

        required_keys = ["timestamp", "scenario", "engine_on", "obd", "telemetry", "health", "alerts"]
        for k in required_keys:
            assert k in s, f"Missing key: {k}"

        # Print a sample payload
        print("      ✓ Schema valid. Sample payload:")
        print("      " + json.dumps(s, indent=6).replace("\n", "\n      "))
        return True
    except Exception as e:
        print(f"      ✗ Schema test failed: {e}")
        return False

if __name__ == "__main__":
    print("\n╔══════════════════════════════════════╗")
    print("║  VIGYAAN Driver Module — Self Test   ║")
    print("╚══════════════════════════════════════╝\n")

    results = [
        test_imports(),
        test_obd(),
        test_obd_scenarios(),
        test_payload_schema(),
    ]

    passed = sum(results)
    total  = len(results)
    print(f"\n{'─'*40}")
    print(f"  {passed}/{total} tests passed")
    if passed == total:
        print("  ✓ Ready to run: python run.py")
    else:
        print("  ✗ Fix errors above before running server")
    print(f"{'─'*40}\n")
