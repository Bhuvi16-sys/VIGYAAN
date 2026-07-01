"""
VIGYAAN — OBD-II Hardware Source (real adapter integration)
===========================================================
Drop-in replacement for SimulatedSource that reads live data from a real
OBD-II adapter (ELM327 USB / Bluetooth / WiFi) via the python-obd library.

Install dependency (not in requirements.txt by default — add when ready):
    pip install obd>=0.7.1

Usage
-----
    from modules.obd_telemetry.core.hardware_source import HardwareSource
    from modules.obd_telemetry.core.obd_simulator  import OBDSimulator

    source = HardwareSource(port="/dev/ttyUSB0")   # or "COM3" on Windows
    obd    = OBDSimulator(source=source)
    obd.start()

No changes are needed in server.py, run.py, HealthEngine, or AlertEngine.

Integration notes
-----------------
- python-obd polls PIDs asynchronously; HardwareSource buffers the most
  recent value for each PID and returns it on step().
- Real hardware does not support "scenarios" — set_target_scenario() is a
  deliberate no-op and valid_scenarios returns [].
- Some PIDs (brake_wear, tire_pressure) are not available via standard OBD-II;
  those fields are filled with safe sentinel values (0.0 / 33.0) until a
  CAN-bus extension or proprietary PID mapping is provided.
- DTC codes are read via obd.query(obd.commands.GET_DTC).
"""

from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)

try:
    import obd as obd_lib  # type: ignore
    _OBD_AVAILABLE = True
except ImportError:
    _OBD_AVAILABLE = False
    log.warning(
        "python-obd not installed. HardwareSource will raise RuntimeError on connect(). "
        "Run: pip install obd>=0.7.1"
    )

from modules.obd_telemetry.core.obd_simulator import TelemetrySource


class HardwareSource(TelemetrySource):
    """
    Reads live data from a real OBD-II adapter.

    Implements TelemetrySource so it can be swapped into OBDSimulator with
    zero changes to any other module.

    Parameters
    ----------
    port : str | None
        Serial port of the ELM327 adapter (e.g. "/dev/ttyUSB0" or "COM3").
        None = let python-obd auto-detect.

    Supported PIDs (standard SAE J1979)
    ------------------------------------
    SPEED              → speed_kmh
    RPM                → rpm
    THROTTLE_POS       → throttle_pct
    ENGINE_LOAD        → engine_load_pct
    COOLANT_TEMP       → coolant_temp_c
    CONTROL_MODULE_VOLTAGE → battery_voltage
    FUEL_LEVEL         → fuel_level_pct
    GET_DTC            → dtc_codes

    Not-available via standard OBD-II (filled with sentinel values)
    ---------------------------------------------------------------
    brake_wear_pct     → 0.0  (requires proprietary CAN extension)
    tire_pressure_psi  → 33.0 (requires TPMS CAN extension)
    steering_angle_deg → 0.0  (requires CAN chassis module)
    """

    def __init__(self, port: Optional[str] = None) -> None:
        if not _OBD_AVAILABLE:
            raise RuntimeError(
                "python-obd is not installed. Run: pip install obd>=0.7.1"
            )

        self._port       = port
        self._connection = None
        self._prev_speed_ms: float = 0.0
        self._connect()

    def _connect(self) -> None:
        """Open connection to the OBD-II adapter."""
        log.info("Connecting to OBD-II adapter on port=%s ...", self._port or "auto")
        self._connection = obd_lib.OBD(portstr=self._port, fast=False)
        if self._connection.is_connected():
            log.info("OBD-II adapter connected: %s", self._connection.port_name())
        else:
            log.warning("OBD-II adapter not connected — hardware data will be zeros.")

    # ── TelemetrySource interface ──────────────────────────────────────────

    @property
    def valid_scenarios(self) -> list[str]:
        """Hardware source does not support synthetic scenarios."""
        return []

    @property
    def current_scenario(self) -> str:
        return "hardware"

    def set_target_scenario(self, scenario: str) -> None:
        """No-op — real hardware does not have switchable scenarios."""
        log.debug("set_target_scenario('%s') ignored for HardwareSource", scenario)

    def get_dtc_codes(self) -> list[str]:
        """Query live DTC codes from the vehicle's ECU."""
        if not (self._connection and self._connection.is_connected()):
            return []
        try:
            response = self._connection.query(obd_lib.commands.GET_DTC)
            if response.is_null():
                return []
            return [str(code) for code, _ in response.value]
        except Exception:
            log.exception("Failed to read DTC codes from hardware")
            return []

    def step(self, dt: float) -> dict[str, float]:
        """
        Read the latest PID values from the adapter.

        *dt* is used only to compute acceleration (Δv/Δt).
        Returns a dict with the same keys as SimulatedSource.step().
        """
        raw = self._read_pids()

        speed_ms     = raw["speed_kmh"] / 3.6
        accel_ms2    = (speed_ms - self._prev_speed_ms) / dt if dt > 0 else 0.0
        self._prev_speed_ms = speed_ms

        # Fields not available via standard OBD-II — use sentinel values.
        # Replace with proprietary CAN queries when available.
        raw.update({
            "gear":               float(self._estimate_gear(raw["speed_kmh"], raw["rpm"])),
            "brake_pct":          0.0,      # not available via standard OBD-II
            "acceleration_ms2":   accel_ms2,
            "battery_health_pct": 100.0,    # not available via standard OBD-II
            "brake_wear_pct":     0.0,      # requires proprietary CAN extension
            "tire_pressure_psi":  33.0,     # requires TPMS CAN extension
            "steering_angle_deg": 0.0,      # requires chassis CAN module
        })
        return raw

    # ── Private helpers ────────────────────────────────────────────────────

    def _read_pids(self) -> dict[str, float]:
        """Query each standard PID and return a flat dict of float values."""
        if not (self._connection and self._connection.is_connected()):
            return self._zero_payload()

        def query(cmd) -> float:
            try:
                r = self._connection.query(cmd)
                return float(r.value.magnitude) if not r.is_null() else 0.0
            except Exception:
                return 0.0

        return {
            "speed_kmh":       query(obd_lib.commands.SPEED),
            "rpm":             query(obd_lib.commands.RPM),
            "throttle_pct":    query(obd_lib.commands.THROTTLE_POS),
            "engine_load_pct": query(obd_lib.commands.ENGINE_LOAD),
            "coolant_temp_c":  query(obd_lib.commands.COOLANT_TEMP),
            "battery_voltage": query(obd_lib.commands.CONTROL_MODULE_VOLTAGE),
            "fuel_level_pct":  query(obd_lib.commands.FUEL_LEVEL),
        }

    @staticmethod
    def _zero_payload() -> dict[str, float]:
        """Return a safe all-zeros payload when the adapter is disconnected."""
        return {
            "speed_kmh": 0.0, "rpm": 0.0, "throttle_pct": 0.0,
            "engine_load_pct": 0.0, "coolant_temp_c": 25.0,
            "battery_voltage": 12.6, "fuel_level_pct": 0.0,
        }

    @staticmethod
    def _estimate_gear(speed_kmh: float, rpm: float) -> int:
        """
        Heuristic gear estimation from speed and RPM.

        Real gear position is not available via standard OBD-II PIDs.
        Uses speed/RPM ratio mapped against known gear ratio bands.
        """
        if rpm < 100 or speed_kmh < 1:
            return 1
        # speed_ms / wheel_circumference × 60 = wheel_rpm
        # engine_rpm / wheel_rpm = total_ratio = gear_ratio × final_drive
        from modules.obd_telemetry.core.obd_simulator import (
            _WHEEL_CIRCUMF_M, _GEAR_RATIOS, _FINAL_DRIVE
        )
        speed_ms    = speed_kmh / 3.6
        wheel_rpm   = (speed_ms / _WHEEL_CIRCUMF_M) * 60.0
        if wheel_rpm < 1:
            return 1
        total_ratio = rpm / wheel_rpm
        target      = total_ratio / _FINAL_DRIVE
        # Find closest gear ratio
        diffs = [abs(gr - target) for gr in _GEAR_RATIOS]
        return diffs.index(min(diffs)) + 1
