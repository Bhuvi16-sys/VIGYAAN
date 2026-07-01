"""
VIGYAAN — OBD-II Realistic Telemetry Simulator
===============================================
Physics-based vehicle simulation. All state variables evolve continuously
between ticks — there are no random jumps.

Architecture
------------
    TelemetrySource   — abstract base class; SimulatedSource and HardwareSource
                        implement it.  OBDSimulator accepts any TelemetrySource.
    SimulatedSource   — physics engine (was PhysicsEngine); drives all state
                        variables via ODEs, force balance, and O-U process.
    ScenarioProfile   — frozen dataclass of per-scenario driving parameters.
    HealthEngine      — raw values → 0-100 health scores  (stateless).
    AlertEngine       — raw values → boolean alert flags   (stateless).
    OBDSimulator      — public facade; owns background thread + payload lock.

Hardware integration path
-------------------------
    Swap SimulatedSource for HardwareSource (see core/hardware_source.py) —
    no changes needed in server.py, run.py, HealthEngine, or AlertEngine.

Usage
-----
    obd = OBDSimulator()               # uses SimulatedSource by default
    obd.start()
    snapshot = obd.get_status()        # thread-safe, any time
    obd.set_scenario("engine_overheat")
    obd.reset_trip()
    obd.stop()
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Vehicle physical constants  (representative mid-size sedan)
# ─────────────────────────────────────────────────────────────────────────────

_WHEEL_RADIUS_M:    float      = 0.315
_WHEEL_CIRCUMF_M:   float      = 2.0 * math.pi * _WHEEL_RADIUS_M   # ≈ 1.979 m/rev
_GEAR_RATIOS:       list[float] = [3.545, 1.904, 1.310, 1.030, 0.810, 0.643]
_FINAL_DRIVE:       float      = 3.74
_IDLE_RPM:          float      = 780.0
_UPSHIFT_RPM:       float      = 3100.0
_DOWNSHIFT_RPM:     float      = 1050.0
_VEHICLE_MASS_KG:   float      = 1450.0
_MAX_ENGINE_FORCE:  float      = 7_500.0   # N at full throttle
_MAX_BRAKE_FORCE:   float      = 14_000.0  # N at full braking
_DRAG_K:            float      = 0.42      # 0.5 × Cd × A × ρ_air  (kg/m)
_ROLL_COEFF:        float      = 0.013
_AMBIENT_TEMP_C:    float      = 25.0
_ALTERNATOR_V:      float      = 14.2      # V — healthy charging system
_BATTERY_OCV:       float      = 12.6      # V — fully charged, no alternator
_FUEL_TANK_L:       float      = 50.0
_STEERING_SIGMA:    float      = 3.2       # deg/√s — O-U noise intensity
_STEERING_TAU_S:    float      = 10.0      # s      — O-U mean-reversion τ
_STEERING_MAX_DEG:  float      = 42.0      # hard angle clamp


# ─────────────────────────────────────────────────────────────────────────────
# TelemetrySource — abstract base (Dependency Inversion Principle)
# ─────────────────────────────────────────────────────────────────────────────

class TelemetrySource(ABC):
    """
    Abstract data source for OBDSimulator.

    Any object that produces a dict of raw telemetry metrics each tick is a
    valid source — be it a physics simulator, a hardware OBD-II adapter, or a
    replay of recorded data.

    Implementors
    ------------
    SimulatedSource   — built-in physics engine (default).
    HardwareSource    — real OBD-II adapter via python-obd (see hardware_source.py).
    """

    @abstractmethod
    def step(self, dt: float) -> dict[str, float]:
        """
        Advance the source by *dt* seconds and return raw metric values.

        The returned dict MUST contain at minimum:
            speed_kmh, rpm, gear, throttle_pct, brake_pct, acceleration_ms2,
            engine_load_pct, coolant_temp_c, battery_voltage, battery_health_pct,
            fuel_level_pct, brake_wear_pct, tire_pressure_psi, steering_angle_deg
        """

    @abstractmethod
    def get_dtc_codes(self) -> list[str]:
        """Return active OBD-II DTC fault code strings."""

    @property
    @abstractmethod
    def valid_scenarios(self) -> list[str]:
        """All scenario names this source supports. Empty list = no scenarios."""

    @abstractmethod
    def set_target_scenario(self, scenario: str) -> None:
        """
        Begin transitioning to *scenario*.
        Raises ValueError for unrecognised names.
        No-op for sources that don't support scenarios (e.g. real hardware).
        """

    @property
    @abstractmethod
    def current_scenario(self) -> str:
        """Name of the currently active scenario."""


# ─────────────────────────────────────────────────────────────────────────────
# ScenarioProfile  — frozen dataclass (one per named scenario)
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ScenarioProfile:
    """
    Driving-behaviour parameters for one simulation scenario.

    Core fields
    -----------
    speed_target_kmh     Mean cruising speed the driver aims for (km/h).
    speed_amplitude_kmh  Half-amplitude of sinusoidal speed variation (km/h).
    speed_period_s       Period of the primary speed oscillation (seconds).
    aggressiveness       0.0–1.0 — throttle gain and actuator speed multiplier.
    coolant_eq_c         Max equilibrium coolant temp at 100% engine load (°C).
                         Thermal model interpolates 75 °C (idle) → this value.
    brake_wear_target    Long-run brake-wear target for this scenario (%).
    tire_pressure_target Long-run tyre pressure target (psi).
    battery_sag_factor   Internal-resistance multiplier (1.0 = new battery).
    fuel_multiplier      Fuel burn scalar (1.0 = baseline economy).
    dtc_codes            Active OBD-II fault codes for this scenario.

    Physics-modifier fields  (default 1.0 = no change from nominal)
    ----------------------------------------------------------------
    alternator_factor    Fraction of alternator output available.
                         Blends V_oc from 14.2 V (=1.0) → 12.6 V (=0.0).
    brake_effectiveness  Fraction of nominal braking force available.
                         0.12 = near-failure (almost no stopping power).
    grip_factor          Tyre-road grip multiplier on BOTH drive and brake forces.
                         0.60 = wet tarmac / aquaplaning risk.
    steering_noise_mult  Ornstein-Uhlenbeck σ multiplier.
                         2.0 = heavy rain / panic corrections.
    """

    # ── Required fields ────────────────────────────────────────────────────
    speed_target_kmh:     float
    speed_amplitude_kmh:  float
    speed_period_s:       float
    aggressiveness:       float
    coolant_eq_c:         float
    brake_wear_target:    float
    tire_pressure_target: float
    battery_sag_factor:   float
    fuel_multiplier:      float

    # ── Optional fields (backward-compatible defaults) ─────────────────────
    dtc_codes:            list  = field(default_factory=list)
    alternator_factor:    float = 1.00
    brake_effectiveness:  float = 1.00
    grip_factor:          float = 1.00
    steering_noise_mult:  float = 1.00


# ── Scenario definitions ───────────────────────────────────────────────────────
#
# All 8 scenarios are available at runtime via POST /scenario {"scenario":"<name>"}.
# Transitions between any two take ~15 s (linear interpolation of all parameters).

_PROFILES: dict[str, ScenarioProfile] = {

    # ── Normal city / highway cruising ────────────────────────────────────
    "normal": ScenarioProfile(
        speed_target_kmh     = 60.0,
        speed_amplitude_kmh  = 16.0,
        speed_period_s       = 120.0,
        aggressiveness       = 0.32,
        coolant_eq_c         = 92.0,
        brake_wear_target    = 18.0,
        tire_pressure_target = 33.5,
        battery_sag_factor   = 1.00,
        fuel_multiplier      = 1.00,
        dtc_codes            = [],
    ),

    # ── Heavy rain: reduced grip, wet brakes, extra electrical load ───────
    #    grip=0.60 (aquaplaning risk), brake_eff=0.65 (water on discs),
    #    steer_noise×2 (constant lane corrections needed).
    "heavy_rain": ScenarioProfile(
        speed_target_kmh     = 42.0,
        speed_amplitude_kmh  = 10.0,
        speed_period_s       = 110.0,
        aggressiveness       = 0.20,
        coolant_eq_c         = 88.0,
        brake_wear_target    = 28.0,
        tire_pressure_target = 32.0,
        battery_sag_factor   = 1.30,   # wipers + lights + defroster
        fuel_multiplier      = 1.18,
        dtc_codes            = [],
        alternator_factor    = 1.00,
        brake_effectiveness  = 0.65,
        grip_factor          = 0.60,
        steering_noise_mult  = 2.00,
    ),

    # ── Brake failure: near-zero stopping power, ABS faults ───────────────
    #    brake_eff=0.12 (pad friction material almost gone).
    #    DTC C0031=wheel speed sensor, C0110=ABS motor, C0265=EBCM relay.
    "brake_failure": ScenarioProfile(
        speed_target_kmh     = 55.0,
        speed_amplitude_kmh  = 30.0,
        speed_period_s       = 80.0,
        aggressiveness       = 0.52,
        coolant_eq_c         = 95.0,
        brake_wear_target    = 97.0,
        tire_pressure_target = 33.0,
        battery_sag_factor   = 1.10,
        fuel_multiplier      = 1.10,
        dtc_codes            = ["C0031", "C0110", "C0265"],
        alternator_factor    = 1.00,
        brake_effectiveness  = 0.12,
        grip_factor          = 1.00,
        steering_noise_mult  = 1.70,
    ),

    # ── Battery / charging-system failure ─────────────────────────────────
    #    alternator_factor=0.15 blends V_oc toward 12.6 V.
    #    Under moderate load voltage drops to ~11.8-12.1 V → alert fires.
    #    DTC P0562=system voltage low, P0620/P0625=generator faults.
    "battery_low": ScenarioProfile(
        speed_target_kmh     = 52.0,
        speed_amplitude_kmh  = 12.0,
        speed_period_s       = 120.0,
        aggressiveness       = 0.25,
        coolant_eq_c         = 90.0,
        brake_wear_target    = 20.0,
        tire_pressure_target = 33.5,
        battery_sag_factor   = 2.50,   # high internal resistance
        fuel_multiplier      = 1.05,
        dtc_codes            = ["P0562", "P0620", "P0625"],
        alternator_factor    = 0.15,
        brake_effectiveness  = 1.00,
        grip_factor          = 1.00,
        steering_noise_mult  = 1.00,
    ),

    # ── Engine overheat: severe cooling-system failure ─────────────────────
    #    coolant_eq_c=128 °C; thermal lag converges past 115 °C alert in ~4 min.
    #    Represents clogged radiator, stuck thermostat, or low coolant level.
    #    DTC P0217=over-temp, P0116=coolant sensor, P0118=sensor high.
    "engine_overheat": ScenarioProfile(
        speed_target_kmh     = 70.0,
        speed_amplitude_kmh  = 16.0,
        speed_period_s       = 90.0,
        aggressiveness       = 0.50,
        coolant_eq_c         = 128.0,
        brake_wear_target    = 25.0,
        tire_pressure_target = 34.2,   # thermal expansion
        battery_sag_factor   = 1.20,
        fuel_multiplier      = 1.22,   # cooling fans at max draw
        dtc_codes            = ["P0217", "P0116", "P0118"],
        alternator_factor    = 1.00,
        brake_effectiveness  = 1.00,
        grip_factor          = 1.00,
        steering_noise_mult  = 1.00,
    ),

    # ── Aggressive driving: high speed, hard braking, high fuel burn ───────
    #    DTC P0300=random misfire, P0420=catalyst efficiency below threshold.
    "aggressive_driving": ScenarioProfile(
        speed_target_kmh     = 105.0,
        speed_amplitude_kmh  = 32.0,
        speed_period_s       = 55.0,
        aggressiveness       = 0.95,
        coolant_eq_c         = 104.0,
        brake_wear_target    = 72.0,
        tire_pressure_target = 33.0,
        battery_sag_factor   = 1.40,
        fuel_multiplier      = 2.10,
        dtc_codes            = ["P0300", "P0420"],
        alternator_factor    = 1.00,
        brake_effectiveness  = 1.00,
        grip_factor          = 1.00,
        steering_noise_mult  = 1.45,
    ),

    # ── Legacy scenarios (kept for backward compatibility) ─────────────────
    "degraded": ScenarioProfile(
        speed_target_kmh     = 76.0,
        speed_amplitude_kmh  = 22.0,
        speed_period_s       = 90.0,
        aggressiveness       = 0.60,
        coolant_eq_c         = 108.0,
        brake_wear_target    = 63.0,
        tire_pressure_target = 28.5,
        battery_sag_factor   = 2.20,
        fuel_multiplier      = 1.42,
        dtc_codes            = ["P0420", "P0128"],
    ),
    "critical": ScenarioProfile(
        speed_target_kmh     = 96.0,
        speed_amplitude_kmh  = 28.0,
        speed_period_s       = 65.0,
        aggressiveness       = 0.88,
        coolant_eq_c         = 124.0,
        brake_wear_target    = 87.0,
        tire_pressure_target = 22.5,
        battery_sag_factor   = 4.50,
        fuel_multiplier      = 1.90,
        dtc_codes            = ["P0420", "P0217", "C0040"],
    ),
}

_VALID_SCENARIOS: list[str] = list(_PROFILES.keys())


# ─────────────────────────────────────────────────────────────────────────────
# _BlendedProfile — lightweight holder for interpolated scenario parameters
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _BlendedProfile:
    """All scenario parameters interpolated at a given transition alpha."""
    speed_target_kmh:    float
    speed_amplitude_kmh: float
    speed_period_s:      float
    aggressiveness:      float
    coolant_eq_c:        float
    brake_wear_target:   float
    tire_pressure_target:float
    battery_sag_factor:  float
    fuel_multiplier:     float
    alternator_factor:   float
    brake_effectiveness: float
    grip_factor:         float
    steering_noise_mult: float


# ─────────────────────────────────────────────────────────────────────────────
# SimulatedSource  (implements TelemetrySource)
# ─────────────────────────────────────────────────────────────────────────────

class SimulatedSource(TelemetrySource):
    """
    Physics-based vehicle simulation engine.

    Each call to step(dt) advances 12 coupled subsystems by *dt* seconds:
        1. Target speed wave (sinusoidal driver intent)
        2. Throttle / brake demand (proportional controller + actuator lag)
        3. Longitudinal force balance  (F=ma integration)
        4. Gear selection (hysteresis guard against hunting)
        5. RPM (analytically derived — no sampling)
        6. Engine load (throttle × RPM-fraction composite)
        7. Coolant temperature (first-order thermal lag)
        8. Battery voltage (alternator + internal-resistance sag)
        9. Fuel depletion (load-aware consumption)
       10. Brake wear (accumulation + slow EMA drift)
       11. Tyre pressure (temperature-coupled, very slow)
       12. Steering angle (Ornstein-Uhlenbeck mean-reverting walk)

    Thread safety
    -------------
    set_target_scenario() and get_dtc_codes() are lock-protected.
    step() is NOT reentrant — call from the simulation thread only.
    """

    # ── Class-level physics constants ──────────────────────────────────────
    _TRANSITION_S:   float = 15.0   # seconds for a full scenario transition
    _COOLANT_IDLE_C: float = 75.0   # thermostat-maintained idle floor (°C)
    _THERMAL_TAU_S:  float = 90.0   # thermal time constant (seconds)
    _BASE_SAG_V:     float = 0.50   # base battery sag coefficient (V / unit)

    def __init__(self, initial_scenario: str = "normal") -> None:
        _validate_scenario(initial_scenario)

        # ── Scenario transition state ──────────────────────────────────────
        self._lock:            threading.Lock = threading.Lock()
        self._scenario:        str            = initial_scenario
        self._target_scenario: str            = initial_scenario
        self._alpha:           float          = 1.0   # 1.0 = fully settled

        # ── Simulation clock ───────────────────────────────────────────────
        self._sim_t: float = 0.0

        # ── Longitudinal dynamics ──────────────────────────────────────────
        self._speed_ms:      float = random.uniform(8.0, 14.0)
        self._prev_speed_ms: float = self._speed_ms
        self._throttle_pct:  float = 18.0
        self._brake_pct:     float = 0.0
        self._gear:          int   = 2

        # ── Thermal ───────────────────────────────────────────────────────
        self._coolant_c: float = random.uniform(82.0, 92.0)

        # ── Electrical ────────────────────────────────────────────────────
        self._battery_v: float = 14.0

        # ── Fuel ──────────────────────────────────────────────────────────
        self._fuel_pct: float = random.uniform(45.0, 78.0)

        # ── Wear ──────────────────────────────────────────────────────────
        self._brake_wear: float = random.uniform(8.0, 22.0)
        self._tire_psi:   float = random.uniform(32.5, 34.5)

        # ── Steering ──────────────────────────────────────────────────────
        self._steering_deg: float = 0.0

    # ── TelemetrySource interface ──────────────────────────────────────────

    @property
    def valid_scenarios(self) -> list[str]:
        return list(_VALID_SCENARIOS)

    @property
    def current_scenario(self) -> str:
        with self._lock:
            return self._scenario

    def set_target_scenario(self, scenario: str) -> None:
        """Begin a smooth ~15 s transition to *scenario*. Raises ValueError if unknown."""
        _validate_scenario(scenario)
        with self._lock:
            self._target_scenario = scenario
            self._alpha           = 0.0

    def get_dtc_codes(self) -> list[str]:
        with self._lock:
            return list(_PROFILES[self._scenario].dtc_codes)

    def step(self, dt: float = 1.0) -> dict[str, float]:
        """
        Advance the simulation by *dt* seconds.

        Returns a flat dict of all raw simulated metrics.
        Must be called from a single simulation thread only.
        """
        p = self._advance_transition(dt)

        self._sim_t += dt

        self._step_longitudinal(dt, p)
        self._update_gear()
        rpm         = self._speed_to_rpm(self._speed_ms, self._gear)
        engine_load = self._compute_engine_load(rpm)

        coolant_c         = self._step_thermal(dt, p, engine_load)
        battery_v, bh_pct = self._step_electrical(dt, p, engine_load)
        self._step_fuel(dt, p, engine_load)
        self._step_wear(dt, p)
        self._step_steering(dt, p)

        accel_ms2 = (self._speed_ms - self._prev_speed_ms) / dt

        return {
            "speed_kmh":          self._speed_ms * 3.6,
            "rpm":                rpm,
            "gear":               float(self._gear),
            "throttle_pct":       round(self._throttle_pct, 2),
            "brake_pct":          round(self._brake_pct, 2),
            "acceleration_ms2":   accel_ms2,
            "engine_load_pct":    engine_load,
            "coolant_temp_c":     coolant_c,
            "battery_voltage":    battery_v,
            "battery_health_pct": bh_pct,
            "fuel_level_pct":     self._fuel_pct,
            "brake_wear_pct":     self._brake_wear,
            "tire_pressure_psi":  self._tire_psi,
            "steering_angle_deg": self._steering_deg,
        }

    # ── Transition helper ──────────────────────────────────────────────────

    def _advance_transition(self, dt: float) -> _BlendedProfile:
        """Advance alpha and return an interpolated _BlendedProfile."""
        with self._lock:
            self._alpha = min(1.0, self._alpha + dt / self._TRANSITION_S)
            if self._alpha >= 1.0:
                self._scenario = self._target_scenario
            a   = self._alpha
            src = _PROFILES[self._scenario]
            tgt = _PROFILES[self._target_scenario]

        return _BlendedProfile(
            speed_target_kmh     = _lerp(src.speed_target_kmh,      tgt.speed_target_kmh,      a),
            speed_amplitude_kmh  = _lerp(src.speed_amplitude_kmh,   tgt.speed_amplitude_kmh,   a),
            speed_period_s       = _lerp(src.speed_period_s,         tgt.speed_period_s,         a),
            aggressiveness       = _lerp(src.aggressiveness,          tgt.aggressiveness,          a),
            coolant_eq_c         = _lerp(src.coolant_eq_c,            tgt.coolant_eq_c,            a),
            brake_wear_target    = _lerp(src.brake_wear_target,       tgt.brake_wear_target,       a),
            tire_pressure_target = _lerp(src.tire_pressure_target,    tgt.tire_pressure_target,    a),
            battery_sag_factor   = _lerp(src.battery_sag_factor,      tgt.battery_sag_factor,      a),
            fuel_multiplier      = _lerp(src.fuel_multiplier,          tgt.fuel_multiplier,          a),
            alternator_factor    = _lerp(src.alternator_factor,        tgt.alternator_factor,        a),
            brake_effectiveness  = _lerp(src.brake_effectiveness,      tgt.brake_effectiveness,      a),
            grip_factor          = _lerp(src.grip_factor,              tgt.grip_factor,              a),
            steering_noise_mult  = _lerp(src.steering_noise_mult,      tgt.steering_noise_mult,      a),
        )

    # ── Subsystem step methods ─────────────────────────────────────────────

    def _step_longitudinal(self, dt: float, p: _BlendedProfile) -> None:
        """
        Steps 1-3: driver intent wave → demand controller → force balance.

        Two overlapping sine waves produce natural, non-repeating speed variation.
        A proportional controller converts speed error into throttle/brake demand.
        Speed is integrated via F = ma (Euler forward method).
        """
        # Target speed wave
        ph1 = 2.0 * math.pi * self._sim_t / p.speed_period_s
        ph2 = 2.0 * math.pi * self._sim_t / (p.speed_period_s * 2.73)
        wave       = math.sin(ph1) + 0.38 * math.sin(ph2)
        target_kmh = p.speed_target_kmh + p.speed_amplitude_kmh * (wave / 1.38)
        target_kmh = max(5.0, target_kmh)
        target_ms  = target_kmh / 3.6

        # Proportional demand controller
        speed_err = target_ms - self._speed_ms
        kp        = 11.0 + 15.0 * p.aggressiveness
        demand    = max(-100.0, min(100.0, kp * speed_err))

        # First-order actuator lag
        actuator_tau = 2.5 - 1.4 * p.aggressiveness
        ctrl         = self._throttle_pct - self._brake_pct
        ctrl        += (demand - ctrl) * (dt / actuator_tau)
        ctrl         = max(-100.0, min(100.0, ctrl))
        self._throttle_pct = max(0.0,  ctrl)
        self._brake_pct    = max(0.0, -ctrl)

        # Force balance (grip scales both drive and brake; brake_eff attenuates braking only)
        f_drive = (self._throttle_pct / 100.0) * _MAX_ENGINE_FORCE * p.grip_factor
        f_drag  = _DRAG_K * self._speed_ms ** 2
        f_roll  = _ROLL_COEFF * _VEHICLE_MASS_KG * 9.81
        f_brake = (self._brake_pct / 100.0) * _MAX_BRAKE_FORCE * p.grip_factor * p.brake_effectiveness
        f_net   = f_drive - f_drag - f_roll - f_brake

        self._prev_speed_ms = self._speed_ms
        self._speed_ms      = max(0.0, self._speed_ms + (f_net / _VEHICLE_MASS_KG) * dt)

    def _compute_engine_load(self, rpm: float) -> float:
        """Step 6: engine load from throttle position and RPM fraction."""
        rpm_frac = min(1.0, rpm / 5_800.0)
        load     = self._throttle_pct * (0.55 + 0.45 * rpm_frac)
        return max(8.0, min(98.0, load))

    def _step_thermal(
        self, dt: float, p: _BlendedProfile, engine_load: float
    ) -> float:
        """
        Step 7: coolant temperature — scenario-aware first-order thermal lag.

        Target interpolates from 75 °C (idle) to coolant_eq_c (100% load).
        Time constant = 90 s.  engine_overheat profile has eq_c = 128 °C,
        which will cross the 115 °C alert threshold within ~4 minutes.
        """
        target = self._COOLANT_IDLE_C + (
            (p.coolant_eq_c - self._COOLANT_IDLE_C) * (engine_load / 100.0)
        )
        self._coolant_c += (target - self._coolant_c) * (dt / self._THERMAL_TAU_S)
        self._coolant_c  = max(_AMBIENT_TEMP_C, self._coolant_c)
        return self._coolant_c

    def _step_electrical(
        self, dt: float, p: _BlendedProfile, engine_load: float
    ) -> tuple[float, float]:
        """
        Step 8: battery voltage and capacity health.

        V_oc blends between _ALTERNATOR_V (alternator healthy) and _BATTERY_OCV
        (alternator dead), then sags under electrical load.
        Returns (voltage, battery_health_pct).
        """
        v_oc           = _ALTERNATOR_V * p.alternator_factor + _BATTERY_OCV * (1.0 - p.alternator_factor)
        elec_load_norm = 0.25 + 0.75 * (engine_load / 100.0)
        sag            = self._BASE_SAG_V * p.battery_sag_factor * elec_load_norm
        target_v       = max(11.0, min(14.8, v_oc - sag))
        self._battery_v += (target_v - self._battery_v) * (dt / 3.0)

        health_pct = max(0.0, min(100.0, 100.0 * (1.0 - (p.battery_sag_factor - 1.0) / 4.0)))
        return self._battery_v, health_pct

    def _step_fuel(self, dt: float, p: _BlendedProfile, engine_load: float) -> None:
        """Step 9: fuel depletion — load-aware consumption model."""
        if self._speed_ms > 0.5:
            base_l_s  = 0.0015 * p.fuel_multiplier
            load_l_s  = 0.0021 * ((engine_load / 100.0) ** 1.4) * p.fuel_multiplier
            fuel_used = (base_l_s + load_l_s) * dt
            self._fuel_pct = max(0.0, self._fuel_pct - (fuel_used / _FUEL_TANK_L) * 100.0)

    def _step_wear(self, dt: float, p: _BlendedProfile) -> None:
        """Steps 10-11: brake wear accumulation and tyre pressure drift."""
        # Brake wear: small per-event accumulation + slow EMA toward scenario target
        self._brake_wear += (self._brake_pct / 100.0) * 0.000035 * dt
        self._brake_wear += (p.brake_wear_target - self._brake_wear) * (0.00012 * dt)
        self._brake_wear  = max(0.0, min(99.0, self._brake_wear))

        # Tyre pressure: temperature-coupled, very slow EMA
        temp_correction   = (self._coolant_c - 90.0) * 0.004
        effective_target  = p.tire_pressure_target + temp_correction
        self._tire_psi   += (effective_target - self._tire_psi) * (0.00035 * dt)
        self._tire_psi    = max(15.0, min(40.0, self._tire_psi))

    def _step_steering(self, dt: float, p: _BlendedProfile) -> None:
        """
        Step 12: steering angle — Ornstein-Uhlenbeck mean-reverting walk.

            dX = −(X / τ) dt + σ_eff dW

        steering_noise_mult amplifies σ for rain / brake failure / aggression.
        """
        sigma_eff          = _STEERING_SIGMA * p.steering_noise_mult
        noise              = random.gauss(0.0, sigma_eff * math.sqrt(dt))
        revert             = -(self._steering_deg / _STEERING_TAU_S) * dt
        self._steering_deg += noise + revert
        self._steering_deg  = max(-_STEERING_MAX_DEG, min(_STEERING_MAX_DEG, self._steering_deg))

    # ── Private helpers ────────────────────────────────────────────────────

    def _update_gear(self) -> None:
        """
        Select the correct gear from current speed / RPM.

        Hysteresis guard: only downshift if the lower gear's RPM stays
        below _UPSHIFT_RPM (prevents hunting at transition speeds).
        """
        if self._speed_ms < 0.5:
            self._gear = 1
            return

        current_rpm = self._speed_to_rpm(self._speed_ms, self._gear)

        if current_rpm > _UPSHIFT_RPM and self._gear < 6:
            self._gear += 1
        elif current_rpm < _DOWNSHIFT_RPM and self._gear > 1:
            lower_rpm = self._speed_to_rpm(self._speed_ms, self._gear - 1)
            if lower_rpm < _UPSHIFT_RPM:
                self._gear -= 1

    @staticmethod
    def _speed_to_rpm(speed_ms: float, gear: int) -> float:
        """Analytically compute engine RPM from vehicle speed and gear."""
        if speed_ms < 0.1:
            return _IDLE_RPM
        wheel_rps  = speed_ms / _WHEEL_CIRCUMF_M
        engine_rps = wheel_rps * _GEAR_RATIOS[gear - 1] * _FINAL_DRIVE
        return max(_IDLE_RPM, engine_rps * 60.0)


# ─────────────────────────────────────────────────────────────────────────────
# HealthEngine — stateless, independently testable
# ─────────────────────────────────────────────────────────────────────────────

class HealthEngine:
    """
    Converts raw OBD metric values into 0–100 health scores.

    Score semantics: 100 = perfect / new; 0 = critically failed.
    Each metric has a dedicated scoring method — transparent and calibratable.
    Stateless — instantiate once and call compute() freely.
    """

    # ── Warn / critical thresholds ─────────────────────────────────────────
    _THRESHOLDS: dict[str, dict[str, float]] = {
        "brake_wear_pct":    {"warn": 50.0,  "critical": 75.0},
        "battery_voltage":   {"warn": 12.5,  "critical": 12.0},
        "coolant_temp_c":    {"warn": 100.0, "critical": 115.0},
        "tire_pressure_psi": {"warn": 28.0,  "critical": 24.0},
        "fuel_level_pct":    {"warn": 20.0,  "critical": 10.0},
    }

    # Nominal "best" anchor values (100 % end of scale)
    _NOMINAL: dict[str, float] = {
        "brake_wear_pct":    0.0,
        "battery_voltage":   14.4,
        "coolant_temp_c":    85.0,
        "tire_pressure_psi": 34.0,
        "fuel_level_pct":    100.0,
    }

    def compute(self, raw: dict[str, float]) -> dict[str, int]:
        """
        Compute health scores for all monitored sub-systems.

        Returns dict with keys: overall, brake, battery, coolant, tire, fuel.
        All values are integers in [0, 100].
        """
        brake   = self.score_brake(raw["brake_wear_pct"])
        battery = self.score_battery(raw["battery_voltage"])
        coolant = self.score_coolant(raw["coolant_temp_c"])
        tire    = self.score_tire(raw["tire_pressure_psi"])
        fuel    = self.score_fuel(raw["fuel_level_pct"])
        overall = int(round((brake + battery + coolant + tire + fuel) / 5.0))

        return {
            "overall": overall,
            "brake":   brake,
            "battery": battery,
            "coolant": coolant,
            "tire":    tire,
            "fuel":    fuel,
        }

    # ── Per-metric scoring methods ─────────────────────────────────────────

    def score_brake(self, wear_pct: float) -> int:
        t = self._THRESHOLDS["brake_wear_pct"]
        return self._score_higher_worse(
            wear_pct, self._NOMINAL["brake_wear_pct"], t["warn"], t["critical"]
        )

    def score_battery(self, voltage: float) -> int:
        t = self._THRESHOLDS["battery_voltage"]
        return self._score_lower_worse(
            voltage, t["warn"], t["critical"], self._NOMINAL["battery_voltage"]
        )

    def score_coolant(self, temp_c: float) -> int:
        t = self._THRESHOLDS["coolant_temp_c"]
        return self._score_higher_worse(
            temp_c, self._NOMINAL["coolant_temp_c"], t["warn"], t["critical"]
        )

    def score_tire(self, pressure_psi: float) -> int:
        t = self._THRESHOLDS["tire_pressure_psi"]
        return self._score_lower_worse(
            pressure_psi, t["warn"], t["critical"], self._NOMINAL["tire_pressure_psi"]
        )

    def score_fuel(self, level_pct: float) -> int:
        t = self._THRESHOLDS["fuel_level_pct"]
        return self._score_lower_worse(
            level_pct, t["warn"], t["critical"], self._NOMINAL["fuel_level_pct"]
        )

    # ── Generic scoring helpers ────────────────────────────────────────────

    @staticmethod
    def _three_zone_score(
        ratio1: float, ratio2: float, *, past_critical: float = 0.0
    ) -> int:
        """
        Shared three-zone linear scoring kernel.

        Zone 1: 100 → 50  (ratio1 in [0, 1])
        Zone 2:  50 → 10  (ratio2 in [0, 1])
        Zone 3: 10 → floor (past_critical ≥ 0, larger = worse)

        Caller is responsible for computing zone ratios and past_critical.
        """
        if ratio1 <= 0.0:
            return 100
        if ratio1 < 1.0:
            return max(0, int(round(100.0 - ratio1 * 50.0)))
        if ratio2 < 1.0:
            return max(0, int(round(50.0 - ratio2 * 40.0)))
        return max(0, int(round(10.0 - past_critical)))

    @classmethod
    def _score_higher_worse(
        cls, value: float, nominal: float, warn: float, critical: float
    ) -> int:
        """Three-zone score for metrics where larger = worse (brake wear, coolant)."""
        if value <= nominal:
            return 100
        ratio1 = (value - nominal) / (warn - nominal) if warn != nominal else 0.0
        ratio2 = (value - warn) / (critical - warn) if critical != warn else 0.0
        excess = max(0.0, value - critical) * 1.5
        return cls._three_zone_score(ratio1, ratio2, past_critical=excess)

    @classmethod
    def _score_lower_worse(
        cls, value: float, warn: float, critical: float, nominal: float
    ) -> int:
        """Three-zone score for metrics where smaller = worse (battery, tire, fuel)."""
        if value >= nominal:
            return 100
        ratio1 = (nominal - value) / (nominal - warn) if nominal != warn else 0.0
        ratio2 = (warn - value) / (warn - critical) if warn != critical else 0.0
        deficit = max(0.0, critical - value) * 4.0
        return cls._three_zone_score(ratio1, ratio2, past_critical=deficit)


# ─────────────────────────────────────────────────────────────────────────────
# AlertEngine — stateless, independently testable
# ─────────────────────────────────────────────────────────────────────────────

class AlertEngine:
    """
    Derives boolean safety alert flags from raw OBD metric values.

    All thresholds are explicit class-level constants — auditable at a glance.
    Stateless — instantiate once and call compute() freely.
    """

    _BRAKE_CRIT:      float = 75.0
    _BATTERY_CRIT:    float = 12.0
    _COOLANT_CRIT:    float = 115.0
    _TIRE_CRIT:       float = 24.0
    _FUEL_WARN:       float = 20.0    # earlier notice
    _FUEL_CRIT:       float = 10.0    # urgent
    _SUSPENSION_WARN: float = 0.80    # g — reserved for road_hazard integration

    def compute(self, raw: dict[str, float], dtc_codes: list[str]) -> dict:
        """
        Compute all alert flags from a raw-values snapshot.

        Parameters
        ----------
        raw       : raw metric values from TelemetrySource.step()
        dtc_codes : active DTC fault code strings

        Returns a stable dict — safe for Context Engine to rely on.
        """
        return {
            "brake_critical":    raw["brake_wear_pct"]    >= self._BRAKE_CRIT,
            "battery_low":       raw["battery_voltage"]   <= self._BATTERY_CRIT,
            "overheating":       raw["coolant_temp_c"]    >= self._COOLANT_CRIT,
            "tire_pressure_low": raw["tire_pressure_psi"] <= self._TIRE_CRIT,
            "fuel_low":          raw["fuel_level_pct"]    <= self._FUEL_WARN,
            "fuel_critical":     raw["fuel_level_pct"]    <= self._FUEL_CRIT,
            # Reserved for road_hazard module injection; always False until then
            "suspension_spike":  raw.get("suspension_g", 0.0) >= self._SUSPENSION_WARN,
            "dtc_active":        len(dtc_codes) > 0,
            "dtc_codes":         list(dtc_codes),
        }


# ─────────────────────────────────────────────────────────────────────────────
# OBDSimulator — public API surface (only class server.py should import)
# ─────────────────────────────────────────────────────────────────────────────

class OBDSimulator:
    """
    Thread-safe OBD-II telemetry facade.

    Orchestrates a TelemetrySource, HealthEngine, and AlertEngine.
    Runs a background daemon thread that produces telemetry at *update_hz*.

    Dependency injection
    --------------------
    All three engines are injected via constructor — default to simulated
    behaviour.  Swap `source` for a HardwareSource to connect real hardware
    with zero changes to this class or to server.py.

    Public methods
    --------------
    start()                  Start the background simulation loop (idempotent).
    stop()                   Gracefully stop; waits up to 3 s for clean join.
    get_status() → dict      Thread-safe snapshot of the latest telemetry.
    set_scenario(name)       Begin a smooth scenario transition (~15 s).
    reset_trip()             Reset trip odometer to 0.0 km.
    get_valid_scenarios()    List of valid scenario name strings.

    JSON contract  (get_status() return value)
    ------------------------------------------
    Top-level keys are STABLE — additions only, never removals or renames.

        timestamp   ISO-8601 UTC
        scenario    current scenario name
        engine_on   bool (always True in simulation)
        obd         primary OBD-II channel readings
        telemetry   extended vehicle state
        health      0-100 scores per sub-system
        alerts      boolean safety flags + dtc_codes
    """

    def __init__(
        self,
        initial_scenario: str                     = "normal",
        update_hz:        float                   = 1.0,
        source:           Optional[TelemetrySource] = None,
        health_engine:    Optional[HealthEngine]    = None,
        alert_engine:     Optional[AlertEngine]     = None,
    ) -> None:
        self._source  = source        or SimulatedSource(initial_scenario)
        self._health  = health_engine or HealthEngine()
        self._alerts  = alert_engine  or AlertEngine()

        self._update_hz: float = update_hz

        # ── Persistent accumulators ────────────────────────────────────────
        self._odometer_km:   float = random.uniform(12_000.0, 60_000.0)
        self._trip_km:       float = 0.0
        self._engine_on_sec: int   = 0

        # ── Thread control ─────────────────────────────────────────────────
        # Use threading.Event for clean, race-free stop signalling.
        self._stop_event: threading.Event          = threading.Event()
        self._thread:     Optional[threading.Thread] = None

        # ── Output payload — protected by _lock ───────────────────────────
        self._lock:   threading.Lock = threading.Lock()
        self._latest: dict           = {}

        # Prime payload so get_status() is safe even before start()
        self._tick()

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the background simulation loop (idempotent)."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            daemon=True,
            name="OBDSimulatorLoop",
        )
        self._thread.start()
        log.info("OBDSimulator started (%.1f Hz)", self._update_hz)

    def stop(self) -> None:
        """Gracefully stop the simulation thread (waits up to 3 seconds)."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
            if self._thread.is_alive():
                log.warning("OBDSimulator thread did not stop within 3 s")
        self._thread = None
        log.info("OBDSimulator stopped")

    # ── Public API ─────────────────────────────────────────────────────────

    def get_status(self) -> dict:
        """Thread-safe shallow copy of the latest telemetry payload."""
        with self._lock:
            return dict(self._latest)

    def set_scenario(self, scenario: str) -> None:
        """Begin a smooth ~15 s transition to *scenario*. Raises ValueError if unknown."""
        self._source.set_target_scenario(scenario)

    def reset_trip(self) -> None:
        """Reset the trip odometer to 0.0 km (thread-safe)."""
        with self._lock:
            self._trip_km = 0.0

    def get_valid_scenarios(self) -> list[str]:
        return self._source.valid_scenarios

    # ── Internal loop ──────────────────────────────────────────────────────

    def _loop(self) -> None:
        """Background thread body — calls _tick() at the configured rate."""
        interval = 1.0 / self._update_hz
        while not self._stop_event.is_set():
            t0 = time.monotonic()
            self._tick()
            elapsed    = time.monotonic() - t0
            sleep_for  = interval - elapsed
            if sleep_for > 0.0:
                # Use Event.wait so stop() wakes us immediately
                self._stop_event.wait(timeout=sleep_for)

    def _tick(self) -> None:
        """
        One simulation tick — ALWAYS runs to completion even if an error occurs.

        Steps:
        1. Advance TelemetrySource → raw metrics.
        2. Update accumulators (odometer, trip, engine-on time).
        3. Compute health scores.
        4. Compute alert flags.
        5. Assemble payload.
        6. Atomically replace _latest under _lock.
        """
        try:
            dt  = 1.0 / self._update_hz
            raw = self._source.step(dt)

            # ── Accumulators — computed before lock, written atomically ─────
            dist_km       = (raw["speed_kmh"] / 3_600.0) * dt
            new_odometer  = self._odometer_km + dist_km
            new_trip      = self._trip_km + dist_km
            new_engine_sec = self._engine_on_sec + 1

            health    = self._health.compute(raw)
            dtc_codes = self._source.get_dtc_codes()
            alerts    = self._alerts.compute(raw, dtc_codes)

            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "scenario":  self._source.current_scenario,
                "engine_on": True,

                "obd": {
                    "speed_kmh":       round(raw["speed_kmh"],       1),
                    "rpm":             int(raw["rpm"]),
                    "gear":            int(raw["gear"]),
                    "throttle_pct":    round(raw["throttle_pct"],    1),
                    "battery_voltage": round(raw["battery_voltage"], 2),
                    "coolant_temp_c":  round(raw["coolant_temp_c"],  1),
                    "fuel_level_pct":  round(raw["fuel_level_pct"],  1),
                    "engine_load_pct": round(raw["engine_load_pct"], 1),
                    "dtc_codes":       list(dtc_codes),
                },

                "telemetry": {
                    "brake_wear_pct":     round(raw["brake_wear_pct"],    1),
                    "tire_pressure_psi":  round(raw["tire_pressure_psi"], 1),
                    "steering_angle_deg": round(raw["steering_angle_deg"],1),
                    "acceleration_ms2":   round(raw["acceleration_ms2"],  3),
                    "brake_pct":          round(raw["brake_pct"],         1),
                    "odometer_km":        int(new_odometer),
                    "trip_km":            round(new_trip, 2),
                    "engine_on_sec":      new_engine_sec,
                },

                "health": {
                    **health,
                    "battery_capacity": int(round(raw["battery_health_pct"])),
                },

                "alerts": alerts,
            }

            # ── Atomic write (accumulators + payload together) ────────────
            with self._lock:
                self._odometer_km   = new_odometer
                self._trip_km       = new_trip
                self._engine_on_sec = new_engine_sec
                self._latest        = payload

        except Exception:
            log.exception("OBDSimulator._tick() raised an unhandled exception")


# ─────────────────────────────────────────────────────────────────────────────
# Module-level helpers
# ─────────────────────────────────────────────────────────────────────────────

def _lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation: a at t=0, b at t=1."""
    return a + (b - a) * t


def _validate_scenario(scenario: str) -> None:
    """Raise ValueError if *scenario* is not a recognised name."""
    if scenario not in _PROFILES:
        raise ValueError(
            f"Unknown scenario '{scenario}'. "
            f"Valid options: {_VALID_SCENARIOS}"
        )
