"""
VIGYAAN — Main Orchestrator
Launches both modular services (Driver Monitoring + OBD-II Simulation) concurrently.
"""

import os
import sys
import subprocess
import time

def main():
    root_dir = os.path.dirname(os.path.abspath(__file__))
    venv_python = os.path.join(root_dir, "venv", "Scripts", "python.exe")
    if not os.path.exists(venv_python):
        # Fallback to the same interpreter that launched this script
        venv_python = sys.executable

    print("\n╔══════════════════════════════════════════════════════╗")
    print("║            VIGYAAN — Service Orchestrator            ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║    1. Driver Monitoring (Port 5001)                  ║")
    print("║    2. OBD-II Telemetry (Port 5002)                   ║")
    print("║    3. Road Hazard Detection (Port 5003)              ║")
    print("║    4. Context Engine     (Port 5000)  <- Akanksha    ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║  Dashboard:                                          ║")
    print("║    Open modules/driver_monitoring/dashboard/index.html║")
    print("╚══════════════════════════════════════════════════════╝\n")

    # Set environment with UTF-8 encoding support
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    processes = []
    try:
        # 1. Start Driver Monitoring
        print("[Orchestrator] Starting Driver Monitoring Module...")
        driver_script = os.path.join(root_dir, "modules", "driver_monitoring", "run.py")
        p_driver = subprocess.Popen(
            [venv_python, driver_script],
            cwd=root_dir,
            env=env
        )
        processes.append(p_driver)

        # Give it a second to bind port
        time.sleep(1.5)

        # 2. Start OBD Telemetry
        print("[Orchestrator] Starting OBD-II Telemetry Module...")
        obd_script = os.path.join(root_dir, "modules", "obd_telemetry", "run.py")
        p_obd = subprocess.Popen(
            [venv_python, obd_script],
            cwd=root_dir,
            env=env
        )
        processes.append(p_obd)

        # 3. Start Road Hazard Detection
        print("[Orchestrator] Starting Road Hazard Detection Module...")

        road_dir = os.path.join(root_dir, "modules", "road_hazard")

        p_road = subprocess.Popen(
            [venv_python, "start_service.py"],
            cwd=road_dir,
            env=env
        )

        processes.append(p_road)

        print("\n[Orchestrator] All services are running. Press Ctrl+C to terminate all.\n")

        # 3. Context Engine (Akanksha)
        print("[Orchestrator] Starting Context Reasoning Engine...")
        p_engine = subprocess.Popen(
            [venv_python, "-m", "context_engine.api.server"],
            cwd=root_dir, env=env
        )
        processes.append(("Context Engine", p_engine))

        print("\n[Orchestrator] All 4 services running. Press Ctrl+C to terminate.\n")

        # Keep main thread alive
        while True:
            # Check if any process terminated unexpectedly
            for name, p in processes:
                if p.poll() is not None:
                    print(f"\n[Orchestrator] Service {name} exited unexpectedly with code {p.returncode}")
                    return
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n[Orchestrator] Terminating all services...")
    finally:
        for name, p in processes:
            if p.poll() is None:
                p.terminate()
                p.wait()
        print("[Orchestrator] All services stopped.")

if __name__ == "__main__":
    main()
