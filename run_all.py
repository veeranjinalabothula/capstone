from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(command: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen:
    return subprocess.Popen(command, cwd=cwd, env=env)


def main() -> None:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    processes = [
        run(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001"],
            ROOT / "task1-knowledge-brain",
            env,
        ),
        run(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8002"],
            ROOT / "task3-meeting-to-scope",
            env,
        ),
    ]

    if (ROOT / "task2-inbox-agent" / "node_modules").exists():
        inbox_command = ["npm.cmd", "run", "dev"]
    else:
        inbox_command = ["npm", "run", "dev"]

    processes.append(
        run(inbox_command, ROOT / "task2-inbox-agent", env)
    )

    print("AI Tech Consultant is starting:")
    print("Knowledge Brain: http://127.0.0.1:8001")
    print("Inbox Agent:     http://127.0.0.1:3000")
    print("Meeting Scope:   http://127.0.0.1:8002")
    print("Press Ctrl+C to stop.")

    try:
        for process in processes:
            process.wait()
    except KeyboardInterrupt:
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
