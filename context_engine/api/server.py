"""
VIGYAAN Context Reasoning Engine - API Server
----------------------------------------------
Flask server (Port 5004) that:
  1. Pulls the latest readings from each teammate's Flask module
     (or falls back to mock data if a module isn't running yet)
  2. Runs the Context Reasoning Engine on the combined tick
  3. Exposes the result over HTTP so the dashboard and run_all.py
     can consume it without importing Python directly

Routes:
  GET  /health          -> liveness check
  GET  /risk            -> latest context risk result (JSON)
  GET  /risk/stream     -> Server-Sent Events stream for live dashboard
  POST /risk/mock       -> run engine on a manually POSTed tick (for testing)

Teammate module URLs (update ports once confirmed with team):
  Driver monitoring (Bhuvi + Vaibhav) -> http://localhost:5001/driver/status
  OBD telemetry    (Divyam)           -> http://localhost:5002/telemetry
  Road hazard      (Jatin)            -> http://localhost:5003/detect
"""

import json
import time
import threading
from datetime import datetime, timezone

from flask import Flask, jsonify, Response, request
from flask_cors import CORS

# Add parent directory to path so this file is runnable both standalone
# (python api/server.py from context_engine/) and as part of run_all.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import compute_context_risk
from mock_data.generator import random_tick, RAINFALL_SCENARIO

# ─── Config ──────────────────────────────────────────────────────────────────

PORT = 5000
POLL_INTERVAL_SEC = 2.0   # how often to pull from teammate modules

# Set USE_MOCK = True during development (teammates not running yet).
# Flip to False once all modules are live and confirmed on their ports.
USE_MOCK = False

MODULE_URLS = {
    # Bhuvi's server (port 5001) handles BOTH fatigue + distraction in one response.
    # We call it once and pass the same JSON to both normalize functions.
    "driver_monitoring":  "http://localhost:5001/driver/status",   # Bhuvi+Vaibhav -- confirmed

    # Divyam (port 5002): /telemetry confirmed from his endpoint list
    "obd_module":         "http://localhost:5002/telemetry",  # Divyam -- confirmed

    # Jatin (port 5003): status/hazard_count/hazards[] structure confirmed
    "road_hazard_module": "http://localhost:5003/detect",   # Jatin  -- confirmed
}

# ─── App setup ───────────────────────────────────────────────────────────────

app = Flask(__name__)
CORS(app)
app.config["JSON_SORT_KEYS"] = False

# Shared state: the latest computed result, updated by the background poller
_latest_result = None
_result_lock = threading.Lock()

# ─── Data source: live vs mock ───────────────────────────────────────────────

def _fetch_live_tick():
    """
    Pull latest readings from each teammate's Flask endpoint.

    IMPORTANT — Bhuvi's module (port 5001) returns BOTH fatigue and
    distraction in a single JSON response. We fetch it once and assign
    the same dict to both fatigue_module and distraction_module keys —
    _normalize_fatigue() reads fatigue_score and _normalize_distraction()
    reads distraction_score from the same payload. No data is duplicated;
    both functions just look at different fields of the same object.

    Divyam's module (port 5002) returns nested obd/telemetry/health/alerts.
    Jatin's module (port 5003) returns status/hazard_count/hazards[].
    """
    try:
        import requests
    except ImportError:
        print("[WARN] requests library not installed. pip install requests")
        return random_tick()

    tick = {}

    # ── Bhuvi (port 5001): one call covers both fatigue + distraction ──────
    bhuvi_url = MODULE_URLS.get("driver_monitoring")
    try:
        resp = requests.get(bhuvi_url, timeout=1.5)
        if resp.ok:
            bhuvi_data = resp.json()
            tick["fatigue_module"]     = bhuvi_data   # _normalize_fatigue reads this
            tick["distraction_module"] = bhuvi_data   # _normalize_distraction reads this
        else:
            print(f"[WARN] driver_monitoring returned {resp.status_code}")
            tick["fatigue_module"] = tick["distraction_module"] = None
    except Exception as e:
        print(f"[WARN] driver_monitoring unreachable ({e})")
        tick["fatigue_module"] = tick["distraction_module"] = None

    # ── Divyam (port 5002): OBD telemetry ─────────────────────────────────
    try:
        resp = requests.get(MODULE_URLS["obd_module"], timeout=1.5)
        tick["obd_module"] = resp.json() if resp.ok else None
        if not resp.ok:
            print(f"[WARN] obd_module returned {resp.status_code}")
    except Exception as e:
        print(f"[WARN] obd_module unreachable ({e})")
        tick["obd_module"] = None

    # ── Jatin (port 5003): road hazard detection ───────────────────────────
    try:
        resp = requests.get(MODULE_URLS["road_hazard_module"], timeout=0.5)
        tick["road_hazard_module"] = resp.json() if resp.ok else None
        if not resp.ok:
            print(f"[WARN] road_hazard_module returned {resp.status_code}")
    except Exception as e:
        # Only print once every 30 ticks to avoid log spam when module is down
        if not hasattr(_fetch_live_tick, '_hazard_warn_count'):
            _fetch_live_tick._hazard_warn_count = 0
        _fetch_live_tick._hazard_warn_count += 1
        if _fetch_live_tick._hazard_warn_count == 1 or _fetch_live_tick._hazard_warn_count % 30 == 0:
            print(f"[WARN] road_hazard_module unreachable (Jatin's server not running) — will retry silently")
        tick["road_hazard_module"] = None

    return tick


# Scripted demo scenario state (used in mock mode to cycle through rainfall)
_scenario_index = 0
_scenario = RAINFALL_SCENARIO

def _fetch_mock_tick():
    """
    Cycle through the scripted rainfall scenario for a deterministic,
    demo-ready output instead of random data.
    """
    global _scenario_index
    tick = _scenario[_scenario_index % len(_scenario)]
    _scenario_index += 1
    return tick


def _fetch_tick():
    if USE_MOCK:
        return _fetch_mock_tick()
    return _fetch_live_tick()

# ─── Background polling loop ─────────────────────────────────────────────────

def _polling_loop():
    global _latest_result
    while True:
        try:
            tick = _fetch_tick()
            result = compute_context_risk(tick)
            with _result_lock:
                _latest_result = result
        except Exception as e:
            print(f"[ERROR] Engine tick failed: {e}")
        time.sleep(POLL_INTERVAL_SEC)


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "mode": "mock" if USE_MOCK else "live",
        "port": PORT,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/risk")
def risk():
    """Latest context risk result as JSON. Dashboard polls this."""
    with _result_lock:
        result = _latest_result

    if result is None:
        return jsonify({"error": "Engine not ready yet, try again in a moment"}), 503

    # Return a dashboard-friendly subset by default (exclude heavy normalized data)
    include_debug = request.args.get("debug", "false").lower() == "true"
    if include_debug:
        return jsonify(result)

    return jsonify({
        "timestamp":            result["timestamp"],
        "overall_risk_score":   result["overall_risk_score"],
        "risk_level":           result["risk_level"],
        "urgency":              result["urgency"],
        "contributing_factors": result["contributing_factors"],
        "override_triggered":   result["override_triggered"],
        "recommendations":      result["recommendations"],
        "module_status":        result["module_status"],
    })


@app.route("/risk/stream")
def risk_stream():
    """
    Server-Sent Events stream — dashboard can subscribe to this for live
    updates without polling. Each event is the same JSON as /risk.
    Usage in JS: const es = new EventSource('http://localhost:5000/risk/stream')
    """
    def event_generator():
        last_sent = None
        while True:
            with _result_lock:
                current = _latest_result
            if current and current != last_sent:
                payload = json.dumps({
                    "timestamp":            current["timestamp"],
                    "overall_risk_score":   current["overall_risk_score"],
                    "risk_level":           current["risk_level"],
                    "urgency":              current["urgency"],
                    "contributing_factors": current["contributing_factors"],
                    "override_triggered":   current["override_triggered"],
                    "recommendations":      current["recommendations"],
                    "module_status":        current["module_status"],
                })
                yield f"data: {payload}\n\n"
                last_sent = current
            time.sleep(0.5)

    return Response(event_generator(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/risk/mock", methods=["POST"])
def risk_mock():
    """
    POST a raw tick JSON to run the engine on it directly.
    Useful for testing specific combinations without changing mock scenarios.

    Example:
        curl -X POST http://localhost:5000/risk/mock \\
             -H "Content-Type: application/json" \\
             -d '{"fatigue_module": {"fatigue_score": 90, "face_detected": true, ...}, ...}'
    """
    tick = request.get_json(force=True, silent=True)
    if not tick:
        return jsonify({"error": "Invalid or missing JSON body"}), 400
    try:
        result = compute_context_risk(tick)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─── Entry point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"[VIGYAAN] Context Engine API starting on port {PORT}")
    print(f"[VIGYAAN] Mode: {'MOCK (scripted rainfall scenario)' if USE_MOCK else 'LIVE (polling teammate modules)'}")
    print(f"[VIGYAAN] Endpoints: /health  /risk  /risk/stream  /risk/mock")

    # Start background polling thread (daemon so it dies with the process)
    poller = threading.Thread(target=_polling_loop, daemon=True)
    poller.start()

    app.run(host="0.0.0.0", port=PORT, debug=False)
