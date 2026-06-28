"""
Entry point to run the Driver Monitoring (Fatigue + Distraction) module.
"""

import sys
import os

# Put root directory in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from modules.driver_monitoring.api.server import app, processor

if __name__ == "__main__":
    print("\n╔══════════════════════════════════════════════════════╗")
    print("║        VIGYAAN — Driver Monitoring Module            ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║  API:       http://localhost:5001                    ║")
    print("║  Video:     http://localhost:5001/video_feed         ║")
    print("║  Endpoints:                                          ║")
    print("║    GET  /health                                      ║")
    print("║    GET  /driver/status                               ║")
    print("║    POST /driver/simulate_phone  ← mock phone usage   ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║  Press Ctrl+C to stop                               ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    try:
        processor.start()
        app.run(host="0.0.0.0", port=5001, debug=False, threaded=True)
    except KeyboardInterrupt:
        print("\nStopping Driver Monitoring Module...")
        processor.stop()
