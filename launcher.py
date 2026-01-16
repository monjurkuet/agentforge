#!/usr/bin/env python3
"""
Unified launcher for Autonomous Planner services.
Kills any existing processes and starts fresh instances.
"""

import os
import sys
import signal
import subprocess
import time
import psutil
from pathlib import Path


def find_processes():
    """Find existing planner processes"""
    processes = []
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmdline = proc.info["cmdline"]
            if cmdline and any(
                k in " ".join(cmdline)
                for k in [
                    "planner_api.py",
                    "streamlit_app.py",
                    "working_planner.py",
                    "streamlit",
                    "uv run python planner_api.py",
                ]
            ):
                processes.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return processes


def check_ports():
    """Check if ports 5000 and 8501 are in use"""
    connections = psutil.net_connections(kind="inet")
    occupied_ports = []

    for conn in connections:
        if hasattr(conn, "status") and conn.status == "LISTEN":
            if hasattr(conn, "laddr") and conn.laddr is not None:
                port = conn.laddr.port
                if port in [5000, 8501]:
                    occupied_ports.append(
                        (port, conn.pid if hasattr(conn, "pid") else None)
                    )

    return occupied_ports


def verify_termination():
    """Verify all processes are terminated and ports are free"""
    max_retries = 10
    for attempt in range(max_retries):
        processes = find_processes()
        occupied_ports = check_ports()

        if not processes and not occupied_ports:
            return True, "", ""

        if attempt + 1 < max_retries:
            time.sleep(1)

    # Build error message
    process_msg = f"{len(processes)} processes still running" if processes else ""
    port_msg = (
        f"{len(occupied_ports)} ports still occupied (5000/8501)"
        if occupied_ports
        else ""
    )

    return False, process_msg, port_msg


def kill_existing_processes():
    """Kill any existing planner processes with extreme force"""
    print("🔍 Searching for existing planner processes and checking ports...")

    max_attempts = 5
    for attempt in range(max_attempts):
        processes = find_processes()
        occupied_ports = check_ports()

        if not processes and not occupied_ports:
            print("✅ No existing processes or occupied ports found")
            return True

        if attempt == 0:
            print(f"⚠️  Found {len(processes)} existing processes:")
            for proc in processes:
                try:
                    cmd = " ".join(proc.cmdline())
                    print(f"   - PID {proc.pid}: {cmd[:80]}...")
                except:
                    print(f"   - PID {proc.pid}: [access denied]")

            if occupied_ports:
                print(f"⚠️  Found {len(occupied_ports)} occupied ports:")
                for port, pid in occupied_ports:
                    print(f"   - Port {port} (PID: {pid or 'unknown'})")

        print(f"\n🛑 Attempt {attempt + 1}/{max_attempts}: Killing processes...")

        # Try graceful termination first
        current_processes = processes.copy()
        for proc in current_processes:
            try:
                proc.terminate()
            except psutil.NoSuchProcess:
                pass

        # Wait briefly
        gone, alive = psutil.wait_procs(current_processes, timeout=2)

        # Force kill any survivors
        for proc in alive:
            try:
                print(f"   - Force killing PID {proc.pid}")
                proc.kill()
            except psutil.NoSuchProcess:
                pass

        # For ports, find and kill the processes holding them
        current_occupied_ports = occupied_ports.copy()
        for port, pid in current_occupied_ports:
            if pid:
                try:
                    print(f"   - Killing process holding port {port} (PID {pid})")
                    proc = psutil.Process(pid)
                    proc.kill()
                except:
                    pass

        # Wait then verify
        time.sleep(2)
        is_clean, proc_msg, port_msg = verify_termination()

        if is_clean:
            print("✅ All processes terminated and ports cleared")
            time.sleep(2)  # Extra pause for system cleanup
            return True
        else:
            print(
                f"   ⚠️  Still found {proc_msg}{' and ' if proc_msg and port_msg else ''}{port_msg}"
            )

    print(
        f"❌ Failed to terminate all processes and clear ports after {max_attempts} attempts"
    )
    return False


def start_services():
    """Start API and Streamlit services"""
    repo_root = Path(__file__).parent
    os.chdir(repo_root)

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    print("🚀 Starting Autonomous Planner services...")

    # Start FastAPI backend
    print("📡 Starting FastAPI backend (port 5000)...")
    api_log = open(log_dir / "api.log", "w")
    api_process = subprocess.Popen(
        ["uv", "run", "python", "planner_api.py"],
        stdout=api_log,
        stderr=subprocess.STDOUT,
    )

    time.sleep(3)  # Wait for API to start

    # Start Streamlit frontend
    print("🔍 Starting AgentLens dashboard (port 8501)...")
    streamlit_log = open(log_dir / "streamlit.log", "w")
    # Set PYTHONPATH to include src directory
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{repo_root}/src:{env.get('PYTHONPATH', '')}"
    streamlit_process = subprocess.Popen(
        [
            "uv",
            "run",
            "streamlit",
            "run",
            "src/agentlens/visualization/streamlit_dashboard.py",
            "--server.port",
            "8501",
            "--server.headless",
            "true",
        ],
        stdout=streamlit_log,
        stderr=subprocess.STDOUT,
        env=env,
    )

    time.sleep(5)  # Wait for both services

    # Verify they're running
    api_running = api_process.poll() is None
    streamlit_running = streamlit_process.poll() is None

    if api_running and streamlit_running:
        print("\n✅ Services started successfully!")
        print(f"   📡 API: http://localhost:5000")
        print(f"   🎨 Console: http://localhost:8501")
        print(f"\n📝 Logs: logs/api.log and logs/streamlit.log")
        print("\n🛑 Press Ctrl+C to stop all services")

        # Wait for interrupt
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n\n🛑 Shutting down services...")
            api_process.terminate()
            streamlit_process.terminate()

            # Wait for graceful shutdown
            try:
                api_process.wait(timeout=5)
                streamlit_process.wait(timeout=5)
                print("✅ Services stopped gracefully")
            except subprocess.TimeoutExpired:
                print("⚠️  Force killing processes...")
                api_process.kill()
                streamlit_process.kill()

            sys.exit(0)
    else:
        print("\n❌ Failed to start services")
        if not api_running:
            print("   - API failed to start")
        if not streamlit_running:
            print("   - Streamlit failed to start")
        sys.exit(1)


def main():
    """Main entry point"""
    print("🤖 Autonomous Planner Unified Launcher")
    print("=" * 50)

    try:
        # Step 1: Kill existing processes
        kill_existing_processes()

        # Step 2: Start fresh services
        start_services()

    except KeyboardInterrupt:
        print("\n\n🛑 Launcher interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
