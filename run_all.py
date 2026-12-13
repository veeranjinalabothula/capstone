from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STARTUP_TIMEOUT_SECONDS = 30
HEALTH_POLL_SECONDS = 0.5


@dataclass(frozen=True)
class Service:
    name: str
    port: int
    health_url: str
    command: list[str]
    cwd: Path


def build_services() -> list[Service]:
    required_python_modules = ("uvicorn", "fastapi", "httpx", "bs4", "pydantic")
    missing_python_modules = [
        module for module in required_python_modules
        if importlib.util.find_spec(module) is None
    ]
    if missing_python_modules:
        missing = ", ".join(missing_python_modules)
        raise RuntimeError(
            f"Missing Python dependencies: {missing}. Install requirements.txt in the active environment."
        )

    inbox_root = ROOT / "task2-inbox-agent"
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js was not found on PATH; install Node.js before starting the Inbox Agent.")

    required_node_packages = ("tsx", "express", "zod")
    missing_node_packages = [
        package for package in required_node_packages
        if not (inbox_root / "node_modules" / package).is_dir()
    ]
    if missing_node_packages:
        missing = ", ".join(missing_node_packages)
        raise RuntimeError(
            f"Missing Inbox dependencies: {missing}. Run npm install in task2-inbox-agent."
        )

    tsx_cli = inbox_root / "node_modules" / "tsx" / "dist" / "cli.mjs"
    if not tsx_cli.is_file():
        raise RuntimeError("The tsx launcher is missing. Run npm install in task2-inbox-agent.")

    return [
        Service(
            name="Knowledge Brain",
            port=8001,
            health_url="http://127.0.0.1:8001/health",
            command=[
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
            ],
            cwd=ROOT / "task1-knowledge-brain",
        ),
        Service(
            name="Meeting to Scope",
            port=8002,
            health_url="http://127.0.0.1:8002/health",
            command=[
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8002",
            ],
            cwd=ROOT / "task3-meeting-to-scope",
        ),
        Service(
            name="Inbox Agent",
            port=3000,
            health_url="http://127.0.0.1:3000/health",
            command=[node, str(tsx_cli), "src/server.ts"],
            cwd=inbox_root,
        ),
    ]


def check_ports_available(services: list[Service]) -> None:
    for service in services:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            try:
                listener.bind(("127.0.0.1", service.port))
            except OSError as exc:
                raise RuntimeError(
                    f"{service.name} cannot start: port {service.port} is already in use. "
                    "Stop the existing service yourself, then run this launcher again."
                ) from exc


def is_healthy(service: Service) -> bool:
    try:
        with urllib.request.urlopen(service.health_url, timeout=1.0) as response:
            if response.status != 200:
                return False
            payload = json.load(response)
            return isinstance(payload, dict) and payload.get("status") == "ok"
    except (OSError, TimeoutError, ValueError, urllib.error.URLError):
        return False


def wait_for_service(service: Service, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        return_code = process.poll()
        if return_code is not None:
            raise RuntimeError(
                f"{service.name} exited during startup with code {return_code}."
            )
        if is_healthy(service):
            print(f"{service.name} is healthy at {service.health_url}", flush=True)
            return
        time.sleep(HEALTH_POLL_SECONDS)
    raise RuntimeError(
        f"{service.name} did not become healthy within {STARTUP_TIMEOUT_SECONDS} seconds."
    )


def stop_processes(processes: list[tuple[Service, subprocess.Popen[bytes]]]) -> None:
    for _, process in reversed(processes):
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                if process.poll() is None:
                    raise

    for service, process in reversed(processes):
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print(f"{service.name} did not stop gracefully; terminating it.", file=sys.stderr)
            try:
                process.kill()
            except OSError:
                if process.poll() is None:
                    raise
            process.wait()


def main() -> int:
    processes: list[tuple[Service, subprocess.Popen[bytes]]] = []
    try:
        services = build_services()
        check_ports_available(services)

        print("Starting AI Tech Consultant services...", flush=True)
        for service in services:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            process = subprocess.Popen(
                service.command,
                cwd=service.cwd,
                env=env,
            )
            processes.append((service, process))
            wait_for_service(service, process)

        print(
            "All services are ready. Press Ctrl+C to stop.\n"
            "Knowledge Brain: http://127.0.0.1:8001\n"
            "Inbox Agent:     http://127.0.0.1:3000\n"
            "Meeting Scope:   http://127.0.0.1:8002",
            flush=True,
        )

        while True:
            for service, process in processes:
                return_code = process.poll()
                if return_code is not None:
                    raise RuntimeError(
                        f"{service.name} stopped unexpectedly with code {return_code}."
                    )
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping services...", flush=True)
        return 0
    except (OSError, RuntimeError) as exc:
        print(f"Startup/runtime error: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        stop_processes(processes)


if __name__ == "__main__":
    raise SystemExit(main())
