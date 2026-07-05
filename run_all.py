"""
VIGYAAN — Main Orchestrator
Launches all modular services concurrently.
"""

import os
import sys
import subprocess
import time


def main():
    root_dir = os.path.dirname(os.path.abspath(__file__))

    venv_python = os.path.join(root_dir, "venv", "Scripts", "python.exe")
    if not os.path.exists(venv_python):
        venv_python = sys.executable

    print("\n╔══════════════════════════════════════════════════════╗")
    print("║            VIGYAAN — Service Orchestrator            ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║    1. Driver Monitoring (Port 5001)                  ║")
    print("║    2. OBD-II Telemetry (Port 5002)                   ║")
    print("║    3. Road Hazard Detection (Port 5003)              ║")
    print("║    4. Context Engine (Port 5000)                     ║")
    print("╠══════════════════════════════════════════════════════╣")
    print("║ Dashboard:                                           ║")
    print("║ modules/driver_monitoring/dashboard/index.html       ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    processes = []

    try:

        # =====================================================
        # Driver Monitoring (Uncomment when required)
        # =====================================================
        
        print("[Orchestrator] Starting Driver Monitoring...")
        
        driver_script = os.path.join(
            root_dir,
            "modules",
            "driver_monitoring",
            "run.py"
        )
        
        p_driver = subprocess.Popen(
            [venv_python, driver_script],
            cwd=root_dir,
            env=env
        )
        
        processes.append(("Driver Monitoring", p_driver))
        
        time.sleep(1.5)

        # =====================================================
        # OBD Module
        # =====================================================

        print("[Orchestrator] Starting OBD-II Telemetry Module...")

        obd_script = os.path.join(
            root_dir,
            "modules",
            "obd_telemetry",
            "run.py"
        )

        p_obd = subprocess.Popen(
            [venv_python, obd_script],
            cwd=root_dir,
            env=env
        )

        processes.append(("OBD-II Telemetry", p_obd))

        time.sleep(1)

        # =====================================================
        # Road Hazard Module
        # =====================================================

        print("[Orchestrator] Starting Road Hazard Detection Module...")

        road_dir = os.path.join(
            root_dir,
            "modules",
            "road_hazard"
        )

        p_road = subprocess.Popen(
            [venv_python, "start_service.py"],
            cwd=road_dir,
            env=env
        )

        processes.append(("Road Hazard Detection", p_road))

        time.sleep(1)

        # =====================================================
        # Context Engine
        # =====================================================

        print("[Orchestrator] Starting Context Engine...")

        p_context = subprocess.Popen(
            [venv_python, "-m", "context_engine.api.server"],
            cwd=root_dir,
            env=env
        )

        processes.append(("Context Engine", p_context))

        print("\n======================================================")
        print(" All services started successfully.")
        print(" Press Ctrl+C to stop.")
        print("======================================================\n")

        # =====================================================
        # Monitor Services
        # =====================================================

        while True:

            for name, process in processes:

                if process.poll() is not None:
                    print(
                        f"\n[ERROR] {name} exited with code {process.returncode}"
                    )

                    return

            time.sleep(1)

    except KeyboardInterrupt:

        print("\n[Orchestrator] Stopping all services...")

    finally:

        for name, process in processes:

            if process.poll() is None:
                process.terminate()

        for name, process in processes:

            if process.poll() is None:
                process.wait()

        print("[Orchestrator] All services stopped.")


if __name__ == "__main__":
    main()