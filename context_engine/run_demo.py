"""
VIGYAAN Context Reasoning Engine - Live Demo Runner
-----------------------------------------------------
Runs scripted scenarios through the full engine pipeline and displays
output in a clean, narrated terminal format designed for a judge walkthrough.

Usage (run from context_engine/):
    python run_demo.py                  # default: full rainfall scenario
    python run_demo.py --scenario rain  # rainfall (doc's main example)
    python run_demo.py --scenario dist  # distraction / phone use override
    python run_demo.py --scenario all   # run all scenarios back to back
    python run_demo.py --fast           # no pauses between ticks (CI / quick check)
"""

import sys
import os
import time
import argparse

# Allow running from context_engine/ directly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import compute_context_risk
from mock_data.generator import RAINFALL_SCENARIO, DISTRACTION_SCENARIO, BASELINE_SCENARIO

# ─── Terminal colour codes ────────────────────────────────────────────────────
class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RED     = "\033[91m"
    YELLOW  = "\033[93m"
    GREEN   = "\033[92m"
    CYAN    = "\033[96m"
    BLUE    = "\033[94m"
    MAGENTA = "\033[95m"
    WHITE   = "\033[97m"

# ─── Display helpers ──────────────────────────────────────────────────────────

W = 62   # total width of the demo box

def _bar(char="─", color=C.DIM):
    print(f"{color}{char * W}{C.RESET}")

def _header(text, color=C.CYAN):
    pad = (W - len(text) - 2) // 2
    print(f"{color}{'─' * pad} {C.BOLD}{text}{C.RESET}{color} {'─' * pad}{C.RESET}")

def _blank():
    print()

def _risk_color(level):
    return {
        "LOW":    C.GREEN,
        "MEDIUM": C.YELLOW,
        "HIGH":   C.RED,
    }.get(level, C.WHITE)

def _urgency_icon(urgency):
    return {
        "NONE":     "✓",
        "CAUTION":  "⚠",
        "WARNING":  "⚡",
        "CRITICAL": "🚨",
    }.get(urgency, "•")

def _score_bar(score, width=30):
    """Visual progress bar for the risk score."""
    filled = int((score / 100) * width)
    color = C.GREEN if score < 35 else (C.YELLOW if score < 65 else C.RED)
    bar = f"{color}{'█' * filled}{C.DIM}{'░' * (width - filled)}{C.RESET}"
    return bar

def _module_status_line(module_status):
    icons = {
        "fatigue_module":       ("😴", "Fatigue"),
        "distraction_module":   ("👁", "Distraction"),
        "obd_module":           ("🔧", "OBD-II"),
        "road_hazard_module":   ("🛣", "Road Hazard"),
    }
    parts = []
    for key, (icon, label) in icons.items():
        valid = module_status.get(key, False)
        status_color = C.GREEN if valid else C.DIM
        parts.append(f"{status_color}{icon} {label}{C.RESET}")
    return "  ".join(parts)

# ─── Core display: one tick result ───────────────────────────────────────────

def display_tick(tick_index, result, narrative, pause_sec):
    level = result["risk_level"]
    score = result["overall_risk_score"]
    urgency = result["urgency"]
    factors = result["contributing_factors"]
    override = result["override_triggered"]
    recs = result["recommendations"]
    mod_status = result["module_status"]

    rc = _risk_color(level)
    icon = _urgency_icon(urgency)

    _blank()
    _bar("═", rc)
    print(f"{rc}{C.BOLD}  Tick {tick_index:02d}  │  {icon}  {level}  │  Score: {score:.1f} / 100{C.RESET}")
    _bar("═", rc)

    # Narrative line
    if narrative:
        print(f"{C.CYAN}  ▶  {narrative}{C.RESET}")
        _bar()

    # Score bar
    print(f"  Risk   {_score_bar(score)}  {rc}{C.BOLD}{score:.1f}{C.RESET}")
    _blank()

    # Module status
    print(f"  Modules: {_module_status_line(mod_status)}")
    _blank()

    # Contributing factors
    if factors:
        print(f"{C.BOLD}  Active Risk Factors:{C.RESET}")
        for f in factors:
            marker = f"{C.RED}▲{C.RESET}" if level == "HIGH" else f"{C.YELLOW}▲{C.RESET}"
            print(f"    {marker}  {f}")
    else:
        print(f"  {C.GREEN}No active risk factors.{C.RESET}")

    # Override banner
    if override:
        _blank()
        print(f"  {C.RED}{C.BOLD}⚡ OVERRIDE TRIGGERED: {override}{C.RESET}")

    # Recommendations
    _blank()
    _bar()
    summary = recs.get("summary", "")
    summary_color = rc if level != "LOW" else C.GREEN
    print(f"  {summary_color}{C.BOLD}{summary}{C.RESET}")

    factor_actions = recs.get("factor_actions", [])
    if factor_actions:
        _blank()
        print(f"{C.BOLD}  Actions:{C.RESET}")
        for fa in factor_actions:
            print(f"    {C.CYAN}→{C.RESET}  [{fa['factor']}]")
            print(f"       {fa['action']}")

    speed = recs.get("speed_advice")
    if speed:
        _blank()
        print(f"  {C.YELLOW}⚡ {speed}{C.RESET}")

    _bar("─", C.DIM)

    if pause_sec > 0:
        time.sleep(pause_sec)


# ─── Scenario runners ─────────────────────────────────────────────────────────

def run_scenario(name, description, ticks, narratives, pause_sec):
    _blank()
    _bar("═", C.MAGENTA)
    print(f"{C.MAGENTA}{C.BOLD}  SCENARIO: {name}{C.RESET}")
    print(f"{C.DIM}  {description}{C.RESET}")
    _bar("═", C.MAGENTA)

    for i, tick in enumerate(ticks):
        result = compute_context_risk(tick)
        narrative = narratives[i] if i < len(narratives) else ""
        display_tick(i, result, narrative, pause_sec)

    _blank()
    print(f"{C.MAGENTA}{C.BOLD}  ── End of scenario: {name} ──{C.RESET}")
    _blank()


def demo_rainfall(pause_sec):
    run_scenario(
        name="Rainfall Scenario",
        description="The project's core example — multiple risk factors build up gradually.\n"
                    "  Each tick shows the engine reasoning over all active signals together.",
        ticks=RAINFALL_SCENARIO,
        narratives=[
            "Normal highway driving. All systems nominal.",
            "Driver fatigue begins to rise. Alone, not yet critical.",
            "Rain starts. Camera detects wet road surface. Two factors now co-active — compounding begins.",
            "OBD-II independently flags high brake wear (72%). Three simultaneous factors — engine compounds risk.",
            "Road hazard camera detects a sharp curve 40m ahead. Risk remains HIGH with critical action required.",
        ],
        pause_sec=pause_sec,
    )


def demo_distraction(pause_sec):
    run_scenario(
        name="Distraction & Override Scenario",
        description="Phone usage detected — hard override fires regardless of other factors.\n"
                    "  t2 shows override + compound: phone + pedestrian > phone alone.",
        ticks=DISTRACTION_SCENARIO,
        narratives=[
            "Normal driving. Driver attentive.",
            "Phone usage detected by distraction module. Hard override fires immediately → HIGH.",
            "Phone still in use AND pedestrian detected 25m ahead. Override + compound: score rises further.",
        ],
        pause_sec=pause_sec,
    )


def demo_baseline(pause_sec):
    run_scenario(
        name="Baseline — No False Positives",
        description="Clean driving conditions. Engine should stay LOW throughout.\n"
                    "  Validates the engine doesn't cry wolf on normal inputs.",
        ticks=BASELINE_SCENARIO,
        narratives=[
            "Clear road, attentive driver, healthy vehicle.",
            "Continued clean driving. No change.",
        ],
        pause_sec=pause_sec,
    )


# ─── Entry point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="VIGYAAN Context Engine Demo")
    parser.add_argument(
        "--scenario", choices=["rain", "dist", "baseline", "all"],
        default="rain",
        help="Which scenario to run (default: rain)",
    )
    parser.add_argument(
        "--fast", action="store_true",
        help="No pauses between ticks — useful for quick checks",
    )
    args = parser.parse_args()

    pause = 0.0 if args.fast else 2.5   # seconds between ticks

    # Title screen
    _blank()
    _bar("═", C.CYAN)
    print(f"{C.CYAN}{C.BOLD}")
    print(f"   ██╗   ██╗██╗ ██████╗ ██╗   ██╗ █████╗  █████╗ ███╗   ██╗")
    print(f"   ██║   ██║██║██╔════╝ ╚██╗ ██╔╝██╔══██╗██╔══██╗████╗  ██║")
    print(f"   ██║   ██║██║██║  ███╗ ╚████╔╝ ███████║███████║██╔██╗ ██║")
    print(f"   ╚██╗ ██╔╝██║██║   ██║  ╚██╔╝  ██╔══██║██╔══██║██║╚██╗██║")
    print(f"    ╚████╔╝ ██║╚██████╔╝   ██║   ██║  ██║██║  ██║██║ ╚████║")
    print(f"     ╚═══╝  ╚═╝ ╚═════╝    ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝")
    print(f"{C.RESET}")
    print(f"{C.WHITE}{C.BOLD}   Context Reasoning Engine  —  Live Demo{C.RESET}")
    print(f"{C.DIM}   Vehicle Intelligence Grid for Yielding Adaptive Autonomous Navigation{C.RESET}")
    _bar("═", C.CYAN)
    _blank()
    print(f"{C.DIM}   Mode: {'FAST (no pauses)' if args.fast else f'LIVE ({pause}s between ticks)'}{C.RESET}")
    print(f"{C.DIM}   Scenario: {args.scenario}{C.RESET}")

    if not args.fast:
        print(f"\n{C.DIM}   Starting in 2 seconds...{C.RESET}")
        time.sleep(2)

    if args.scenario == "rain":
        demo_rainfall(pause)
    elif args.scenario == "dist":
        demo_distraction(pause)
    elif args.scenario == "baseline":
        demo_baseline(pause)
    elif args.scenario == "all":
        demo_baseline(pause)
        demo_rainfall(pause)
        demo_distraction(pause)

    # Summary footer
    _bar("═", C.CYAN)
    print(f"{C.CYAN}{C.BOLD}   VIGYAAN — Context Reasoning Engine{C.RESET}")
    print(f"{C.WHITE}   Not four alerts. One intelligent decision.{C.RESET}")
    _bar("═", C.CYAN)
    _blank()


if __name__ == "__main__":
    main()