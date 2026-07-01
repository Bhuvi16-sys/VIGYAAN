"""
VIGYAAN — OBD-II Telemetry API Server
======================================
Flask REST API for the OBD telemetry module.  Runs on localhost:5002 by default.

Configuration (environment variables)
--------------------------------------
OBD_PORT        TCP port to listen on          (default: 5002)
OBD_SCENARIO    Initial driving scenario        (default: normal)
OBD_UPDATE_HZ   Simulation update rate in Hz   (default: 1.0)

Endpoints
---------
GET  /health             Service liveness + current scenario.
GET  /telemetry          Full vehicle telemetry snapshot (primary data feed).
POST /scenario           Switch driving scenario at runtime.

Legacy endpoints (backward-compatible aliases)
----------------------------------------------
GET  /obd/status         → /telemetry
GET  /obd/scenarios      → list scenario names
POST /obd/scenario       → /scenario
POST /obd/reset_trip     → reset trip odometer

Design
------
- One shared OBDSimulator instance (_simulator) created at import time.
  The simulator is STARTED by run.py, not here, so importing for testing
  has no side effects.
- CORS enabled — dashboard on port 5001 fetches freely.
- All responses (including 404 / 405) are JSON — never HTML.
"""

from __future__ import annotations

import logging
import os

from flask import Flask, jsonify, request
from flask_cors import CORS

from modules.obd_telemetry.core.obd_simulator import OBDSimulator

log = logging.getLogger(__name__)

# ── Flask application ─────────────────────────────────────────────────────────

app = Flask(__name__)
CORS(app)

# ── Configuration from environment ────────────────────────────────────────────

_PORT:      int   = int(os.environ.get("OBD_PORT",      5002))
_SCENARIO:  str   =     os.environ.get("OBD_SCENARIO",  "normal")
_UPDATE_HZ: float = float(os.environ.get("OBD_UPDATE_HZ", 1.0))

# ── Shared simulator instance ─────────────────────────────────────────────────
# Named _simulator (not "obd") to avoid shadowing the obd_telemetry package.
# Started by run.py — importing this module for testing is side-effect-free.

_simulator = OBDSimulator(initial_scenario=_SCENARIO, update_hz=_UPDATE_HZ)


# ═════════════════════════════════════════════════════════════════════════════
# Primary endpoints
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/health", methods=["GET"])
def health():
    """
    GET /health — Service liveness check.

    Response
    --------
    {
        "status":    "ok",
        "service":   "vigyaan-obd-telemetry",
        "port":      5002,
        "scenario":  "normal",
        "scenarios": ["normal", "heavy_rain", ...]
    }
    """
    status = _simulator.get_status()
    return jsonify({
        "status":    "ok",
        "service":   "vigyaan-obd-telemetry",
        "port":      _PORT,
        "scenario":  status.get("scenario", "unknown"),
        "scenarios": _simulator.get_valid_scenarios(),
    })


@app.route("/telemetry", methods=["GET"])
def telemetry():
    """
    GET /telemetry — Full vehicle telemetry snapshot.

    Safe to poll every second.  See OBDSimulator.get_status() for full schema.
    """
    return jsonify(_simulator.get_status())


@app.route("/scenario", methods=["POST"])
def set_scenario():
    """
    POST /scenario — Switch the driving scenario at runtime.

    Transitions are smooth (~15 s physics interpolation); values never jump.

    Request body (JSON)
    -------------------
    { "scenario": "<name>" }

    Valid names: normal, heavy_rain, brake_failure, battery_low,
                 engine_overheat, aggressive_driving, degraded, critical

    Responses
    ---------
    200  { "ok": true,  "scenario": "<name>", "message": "Transitioning..." }
    400  { "ok": false, "error": "..." }
    """
    body = request.get_json(force=True, silent=True)

    if not body or "scenario" not in body:
        return jsonify({
            "ok":    False,
            "error": "Request body must be JSON with a 'scenario' key.",
        }), 400

    scenario = str(body["scenario"]).strip()

    try:
        _simulator.set_scenario(scenario)
        log.info("Scenario switching to '%s'", scenario)
        return jsonify({
            "ok":      True,
            "scenario": scenario,
            "message":  f"Transitioning to '{scenario}' (~15 s)",
        })
    except ValueError as exc:
        log.warning("Invalid scenario requested: %s", scenario)
        return jsonify({"ok": False, "error": str(exc)}), 400


# ═════════════════════════════════════════════════════════════════════════════
# Legacy endpoints  (backward-compatible aliases)
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/obd/status", methods=["GET"])
def obd_status():
    """GET /obd/status — Alias for GET /telemetry."""
    return telemetry()


@app.route("/obd/scenarios", methods=["GET"])
def list_scenarios():
    """
    GET /obd/scenarios — List all valid scenario names.

    { "scenarios": ["normal", "heavy_rain", ...] }
    """
    return jsonify({"scenarios": _simulator.get_valid_scenarios()})


@app.route("/obd/scenario", methods=["POST"])
def obd_set_scenario():
    """POST /obd/scenario — Alias for POST /scenario."""
    return set_scenario()


@app.route("/obd/reset_trip", methods=["POST"])
def reset_trip():
    """
    POST /obd/reset_trip — Reset the trip odometer to 0.0 km.

    { "ok": true, "trip_km": 0.0 }
    """
    _simulator.reset_trip()
    return jsonify({"ok": True, "trip_km": 0.0})


# ═════════════════════════════════════════════════════════════════════════════
# Error handlers — always return JSON
# ═════════════════════════════════════════════════════════════════════════════

@app.errorhandler(404)
def not_found(_exc):
    return jsonify({
        "error":     "Not found",
        "endpoints": [
            "GET  /health",
            "GET  /telemetry",
            "POST /scenario",
            "GET  /obd/status",
            "GET  /obd/scenarios",
            "POST /obd/scenario",
            "POST /obd/reset_trip",
        ],
    }), 404


@app.errorhandler(405)
def method_not_allowed(_exc):
    return jsonify({
        "error": "Method not allowed — check the HTTP verb for this endpoint.",
    }), 405
