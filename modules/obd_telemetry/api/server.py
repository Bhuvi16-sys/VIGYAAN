"""
VIGYAAN — OBD-II Telemetry API Server
Runs on localhost:5002
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
from modules.obd_telemetry.core.obd_simulator import OBDSimulator

app = Flask(__name__)
CORS(app)

obd = OBDSimulator(initial_scenario="normal", update_hz=1)

@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "vigyaan-obd-module", "port": 5002})

@app.route("/obd/status")
def obd_status():
    return jsonify(obd.get_status())

@app.route("/obd/scenario", methods=["POST"])
def set_scenario():
    data = request.get_json(force=True)
    scenario = data.get("scenario", "normal")
    try:
        obd.set_scenario(scenario)
        return jsonify({"ok": True, "scenario": scenario})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

if __name__ == "__main__":
    obd.start()
    app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
