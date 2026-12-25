"""Run from the repository root with python -m unittest discover -s tests."""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            time.sleep(1)
            return
        self.send_response(int(self.path[1:]))
        self.end_headers()


class MonitorTests(unittest.TestCase):
    def check(self, script, expected, *args):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / script), *args],
                cwd=directory, capture_output=True, text=True, timeout=15
            )
            self.assertEqual(result.returncode, expected, result.stderr)
            if expected != 2:
                log = next(Path(directory).glob("*.log"))
                self.assertTrue(log.read_text().strip())
            return result.stderr

    def test_http(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                for path, status, message in [
                    ("200", 0, "UP |"), ("503", 1, "503"),
                    ("404", 1, "404"), ("slow", 1, "timed out")
                ]:
                    with self.subTest(path=path):
                        output = self.check("application_health_checker.py", status,
                                            "--url", f"{base}/{path}", "--timeout", "0.4")
                        self.assertIn(message, output)
            finally:
                server.shutdown()

    def test_invalid_inputs(self):
        self.check("application_health_checker.py", 2, "--url", "invalid")
        self.check("application_health_checker.py", 2, "--url", "http://localhost:99999")
        self.check("system_health_monitor.py", 2, "--threshold", "150")
        self.check("system_health_monitor.py", 2, "--max-processes", "0")

    def test_host(self):
        self.check("system_health_monitor.py", 0, "--threshold", "100",
                   "--max-processes", "9999999")
        output = self.check("system_health_monitor.py", 1, "--threshold", "100",
                            "--max-processes", "1")
        self.assertIn("WARNING Processes", output)
