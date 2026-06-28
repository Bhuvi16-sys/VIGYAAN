"""
VIGYAAN — OBD-II Simulator
Generates realistic vehicle telemetry without physical hardware.
Supports three scenarios: normal, degraded, and critical.
"""

import time
import math
import random
import threading
from datetime import datetime, timezone


# ── Scenario presets ──────────────────────────────────────────────────────────

SCENARIOS = {
    "normal": {
        "speed_kmh":          (40,  80),
        "rpm":                (1200, 2800),
        "throttle_pct":       (15,  45),
        "battery_voltage":    (13.8, 14.4),
        "coolant_temp_c":     (85,  95),
        "fuel_level_pct":     (60,  80),
        "engine_load_pct":    (20,  50),
        "brake_wear_pct":     (10,  25),   # 0 = new, 100 = worn out
        "tire_pressure_psi":  (32,  35),
        "suspension_g":       (0.0, 0.3),
    },
    "degraded": {
        "speed_kmh":          (50,  90),
        "rpm":                (2000, 3500),
        "throttle_pct":       (30,  60),
        "battery_voltage":    (12.2, 13.0),
        "coolant_temp_c":     (100, 110),
        "fuel_level_pct":     (20,  40),
        "engine_load_pct":    (55,  75),
        "brake_wear_pct":     (55,  70),
        "tire_pressure_psi":  (26,  30),
        "suspension_g":       (0.3, 0.7),
    },
    "critical": {
        "speed_kmh":          (70, 110),
        "rpm":                (3000, 4500),
        "throttle_pct":       (55,  85),
        "battery_voltage":    (11.5, 12.0),
        "coolant_temp_c":     (115, 130),
        "fuel_level_pct":     (5,   15),
        "engine_load_pct":    (80,  98),
        "brake_wear_pct":     (80,  95),
        "tire_pressure_psi":  (20,  26),
        "suspension_g":       (0.6, 1.2),
    },
}

# Health thresholds (for derived health scores)
THRESHOLDS = {
    "brake_wear_pct":    {"warn": 50,  "critical": 75},
    "battery_voltage":   {"warn": 12.5, "critical": 12.0},
    "coolant_temp_c":    {"warn": 100,  "critical": 115},
    "tire_pressure_psi": {"warn": 28,   "critical": 24},
}

DTC_LIBRARY = {
    "normal":   [],
    "degraded": ["P0420", "P0128"],          # Catalyst below threshold, coolant thermostat
    "critical": ["P0420", "P0217", "C0040"], # + Engine overtemp, right front wheel speed
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _lerp(a, b, t):
    return a + (b - a) * t


def _noisy(value, noise_pct=0.03):
    """Add ±noise_pct Gaussian noise."""
    return value + value * random.gauss(0, noise_pct)


def _health_score(value, metric):
    """Convert a raw metric to a 0–100 health score (100 = perfect)."""
    t = THRESHOLDS.get(metric)
    if not t:
        return 100
    warn, crit = t["warn"], t["critical"]
    # For wear metrics, higher = worse
    if metric in ("brake_wear_pct",):
        if value >= crit:
            return max(0, int(10 - (value - crit)))
        if value >= warn:
            return int(50 - (value - warn) / (crit - warn) * 40)
        return int(100 - (value / warn) * 50)
    # For voltage, lower = worse
    if metric == "battery_voltage":
        if value <= crit:
            return max(0, int((value - 10) / (crit - 10) * 20))
        if value <= warn:
            return int(20 + (value - crit) / (warn - crit) * 40)
        return min(100, int(60 + (value - warn) / (14.4 - warn) * 40))
    # For coolant, higher = worse
    if metric == "coolant_temp_c":
        if value >= crit:
            return max(0, int(100 - (value - 85)))
        if value >= warn:
            return int(50 - (value - warn) / (crit - warn) * 40)
        return 100
    # For tyre pressure, lower = worse
    if metric == "tire_pressure_psi":
        if value <= crit:
            return max(0, int((value - 15) / (crit - 15) * 20))
        if value <= warn:
            return int(20 + (value - crit) / (warn - crit) * 40)
        return min(100, int(60 + (value - warn) / (35 - warn) * 40))
    return 100


# ── Simulator ────────────────────────────────────────────────────────────────

class OBDSimulator:
    """
    Simulates OBD-II + extra vehicle telemetry.
    Smoothly transitions between scenarios on demand.
    Call .get_status() for the latest JSON-ready dict.
    """

    def __init__(self, initial_scenario="normal", update_hz=1):
        self._scenario      = initial_scenario
        self._target        = initial_scenario
        self._update_hz     = update_hz
        self._transition_t  = 1.0          # 0→1, how far into transition
        self._lock          = threading.Lock()
        self._running       = False
        self._thread        = None
        self._odometer_km   = random.randint(12000, 60000)
        self._trip_km       = 0.0
        self._engine_on_sec = 0
        self._latest        = {}
        self._update()

    # ── Public API ────────────────────────────────────────────────────────────

    def set_scenario(self, scenario: str):
        if scenario not in SCENARIOS:
            raise ValueError(f"Unknown scenario: {scenario}. Choose from {list(SCENARIOS)}")
        with self._lock:
            self._target       = scenario
            self._transition_t = 0.0

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def get_status(self):
        with self._lock:
            return dict(self._latest)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _loop(self):
        interval = 1.0 / self._update_hz
        while self._running:
            t0 = time.time()
            self._update()
            elapsed = time.time() - t0
            time.sleep(max(0, interval - elapsed))

    def _update(self):
        # Smooth scenario transition over ~5 seconds
        self._transition_t = min(1.0, self._transition_t + 0.2)
        if self._transition_t >= 1.0:
            self._scenario = self._target

        src = SCENARIOS[self._scenario]
        tgt = SCENARIOS[self._target]
        t   = self._transition_t

        def blend(key):
            lo = _lerp(src[key][0], tgt[key][0], t)
            hi = _lerp(src[key][1], tgt[key][1], t)
            return _noisy(random.uniform(lo, hi))

        speed         = max(0, blend("speed_kmh"))
        rpm           = max(600, blend("rpm"))
        throttle      = max(0, min(100, blend("throttle_pct")))
        battery_v     = max(10, blend("battery_voltage"))
        coolant       = blend("coolant_temp_c")
        fuel          = max(0, min(100, blend("fuel_level_pct")))
        engine_load   = max(0, min(100, blend("engine_load_pct")))
        brake_wear    = max(0, min(100, blend("brake_wear_pct")))
        tire_pressure = max(15, blend("tire_pressure_psi"))
        suspension_g  = max(0, blend("suspension_g"))

        # Accumulate trip
        self._trip_km       += speed / 3600.0
        self._odometer_km   += speed / 3600.0
        self._engine_on_sec += 1

        # Derived health scores
        brake_health   = _health_score(brake_wear,    "brake_wear_pct")
        battery_health = _health_score(battery_v,     "battery_voltage")
        coolant_health = _health_score(coolant,        "coolant_temp_c")
        tire_health    = _health_score(tire_pressure,  "tire_pressure_psi")
        overall_health = int((brake_health + battery_health + coolant_health + tire_health) / 4)

        dtcs = DTC_LIBRARY.get(self._scenario, [])

        payload = {
            "timestamp":        datetime.now(timezone.utc).isoformat(),
            "scenario":         self._scenario,
            "engine_on":        True,

            # Raw OBD-II channels
            "obd": {
                "speed_kmh":        round(speed, 1),
                "rpm":              int(rpm),
                "throttle_pct":     round(throttle, 1),
                "battery_voltage":  round(battery_v, 2),
                "coolant_temp_c":   round(coolant, 1),
                "fuel_level_pct":   round(fuel, 1),
                "engine_load_pct":  round(engine_load, 1),
                "dtc_codes":        dtcs,
            },

            # Extended telemetry
            "telemetry": {
                "brake_wear_pct":   round(brake_wear, 1),
                "tire_pressure_psi": round(tire_pressure, 1),
                "suspension_g":     round(suspension_g, 3),
                "odometer_km":      int(self._odometer_km),
                "trip_km":          round(self._trip_km, 2),
                "engine_on_sec":    self._engine_on_sec,
            },

            # Derived health scores (0–100, 100 = perfect)
            "health": {
                "overall":  overall_health,
                "brake":    brake_health,
                "battery":  battery_health,
                "coolant":  coolant_health,
                "tire":     tire_health,
            },

            # Alert flags
            "alerts": {
                "brake_critical":    brake_wear    >= THRESHOLDS["brake_wear_pct"]["critical"],
                "battery_low":       battery_v     <= THRESHOLDS["battery_voltage"]["critical"],
                "overheating":       coolant       >= THRESHOLDS["coolant_temp_c"]["critical"],
                "tire_pressure_low": tire_pressure <= THRESHOLDS["tire_pressure_psi"]["critical"],
                "dtc_active":        len(dtcs) > 0,
            },
        }

        with self._lock:
            self._latest = payload
