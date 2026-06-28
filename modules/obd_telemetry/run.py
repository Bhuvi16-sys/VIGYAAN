"""
Entry point to run the OBD-II Telemetry Simulator module.
"""

import sys
import os

# Put root directory in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from modules.obd_telemetry.api.server import app, obd

if __name__ == "__main__":
    print("\n╔══════════════════════════════════════════════════════╗")
    print("║          VIGYAAN — OBD-II Telemetry Module           ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║  API:       http://localhost:5002                    ║")
    print("║  Endpoints:                                          ║")
    print("║    GET  /health                                      ║")
    print("║    GET  /obd/status                                  ║")
    print("║    POST /obd/scenario     ← switch simulator scenario║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║  Press Ctrl+C to stop                               ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    try:
        obd.start()
        app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
    except KeyboardInterrupt:
        print("\nStopping OBD-II Telemetry Module...")
        obd.stop()
