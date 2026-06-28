"""
VIGYAAN — Driver Monitoring API Server
Runs on localhost:5001
"""

import time
from flask import Flask, jsonify, request, Response
import os
from flask_cors import CORS
from modules.driver_monitoring.core.camera_processor import CameraProcessor

dashboard_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "dashboard"))
app = Flask(__name__, static_folder=dashboard_dir, static_url_path="")
CORS(app)

# Initialize the camera processor thread
processor = CameraProcessor(camera_index=0, target_fps=20)

@app.route("/")
def index():
    return app.send_static_file("index.html")

@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "vigyaan-driver-monitoring", "port": 5001})

@app.route("/driver/status")
def driver_status():
    return jsonify(processor.get_status())

@app.route("/driver/simulate_phone", methods=["POST"])
def simulate_phone():
    data = request.get_json(force=True)
    simulate = data.get("simulate", False)
    processor.distraction_detector.simulated_phone_use = simulate
    return jsonify({"ok": True, "simulated_phone_use": simulate})

def gen_frames():
    while True:
        frame = processor.get_video_frame()
        if frame is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n\r\n')
        time.sleep(0.05)  # cap frame generation to prevent over-looping

@app.route("/video_feed")
def video_feed():
    """MJPEG stream endpoint for the web dashboard."""
    return Response(gen_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

if __name__ == "__main__":
    processor.start()
    try:
        app.run(host="0.0.0.0", port=5001, debug=False, threaded=True)
    finally:
        processor.stop()
