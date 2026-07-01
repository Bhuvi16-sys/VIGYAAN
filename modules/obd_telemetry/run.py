"""
VIGYAAN — OBD-II Telemetry Module Entry Point
==============================================
Adds the repository root to sys.path so package-style imports work when this
file is launched directly or as a subprocess from run_all.py.

    Direct:    python modules/obd_telemetry/run.py
    Via parent: python run_all.py  (spawns this as a subprocess)

Configuration (environment variables — all optional)
----------------------------------------------------
OBD_PORT        TCP port to listen on          (default: 5002)
OBD_SCENARIO    Initial driving scenario        (default: normal)
OBD_UPDATE_HZ   Simulation update rate in Hz   (default: 1.0)
OBD_LOG_LEVEL   Python log level name          (default: INFO)

The simulator is started here — not in api/server.py — so that importing
the server for testing does not trigger any side effects.
"""

from __future__ import annotations

import logging
import os
import sys

# ── Path bootstrap (must precede all local imports) ───────────────────────────
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# ── Logging — configure before importing application modules ──────────────────
_LOG_LEVEL = os.environ.get("OBD_LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, _LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("vigyaan.obd")

# ── Local imports ─────────────────────────────────────────────────────────────
from modules.obd_telemetry.api.server import app, _simulator  # noqa: E402

# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("OBD_PORT", 5002))

    banner = (
        "\n"
        "  VIGYAAN - OBD-II Telemetry Module\n"
        "  -----------------------------------\n"
        f"  API:      http://localhost:{port}\n"
        "  Endpoints:\n"
        "    GET  /health          liveness check\n"
        "    GET  /telemetry       full telemetry snapshot\n"
        "    POST /scenario        switch scenario\n"
        "    GET  /obd/status      alias for /telemetry\n"
        "    GET  /obd/scenarios   list valid scenarios\n"
        "    POST /obd/scenario    alias for /scenario\n"
        "    POST /obd/reset_trip  reset trip odometer\n"
        "  Fields:\n"
        "    speed  rpm  gear  throttle  accel  engine_load\n"
        "    coolant_temp  battery_voltage  battery_health\n"
        "    fuel_level  brake_wear  tire_pressure  steering\n"
        "  Press Ctrl+C to stop\n"
    )

    log.info(banner)

    try:
        _simulator.start()
        app.run(
            host="0.0.0.0",
            port=port,
            debug=False,
            threaded=True,
            use_reloader=False,   # reloader conflicts with our daemon thread
        )
    except KeyboardInterrupt:
        log.info("Keyboard interrupt received — stopping...")
    finally:
        _simulator.stop()
        log.info("OBD module stopped cleanly.")
