from __future__ import annotations

import socket
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from run_all import Service, check_ports_available, is_healthy, stop_processes, wait_for_service


def service(port: int = 8001) -> Service:
    return Service(
        name="Test service",
        port=port,
        health_url=f"http://127.0.0.1:{port}/health",
        command=["python", "-m", "uvicorn"],
        cwd=Path.cwd(),
    )


class RunAllTests(unittest.TestCase):
    def test_port_conflicts_are_reported_without_reusing_the_port(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, f"port {port} is already in use"):
                check_ports_available([service(port)])

    def test_health_check_requires_an_ok_json_status(self) -> None:
        class Response:
            status = 200

            def __enter__(self) -> Response:
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"status":"ok"}'

        with patch("run_all.urllib.request.urlopen", return_value=Response()):
            self.assertTrue(is_healthy(service()))

        with patch("run_all.urllib.request.urlopen", return_value=ResponseWithPayload(b'{"status":"starting"}')):
            self.assertFalse(is_healthy(service()))

    def test_startup_stops_waiting_when_child_exits(self) -> None:
        process = Mock()
        process.poll.return_value = 2
        with self.assertRaisesRegex(RuntimeError, "exited during startup with code 2"):
            wait_for_service(service(), process)

    def test_shutdown_terminates_and_waits_for_each_child(self) -> None:
        process = Mock()
        process.poll.return_value = None
        stop_processes([(service(), process)])
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)


class ResponseWithPayload:
    status = 200

    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self) -> ResponseWithPayload:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.payload


if __name__ == "__main__":
    unittest.main()
