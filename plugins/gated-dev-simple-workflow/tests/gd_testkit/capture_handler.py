"""The request handler of `CaptureServer`."""

import time
from http.server import BaseHTTPRequestHandler


class CaptureHandler(BaseHTTPRequestHandler):
    """Records the request on the server's `capture` and answers as that says."""

    def do_GET(self) -> None:
        self._answer()

    def do_POST(self) -> None:
        self._answer()

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _answer(self) -> None:
        capture = self.server.capture
        length = int(self.headers.get("Content-Length") or 0)
        capture.requests.append(
            {"method": self.command, "path": self.path, "headers": dict(self.headers), "body": self.rfile.read(length)}
        )
        time.sleep(capture.delay)
        self.send_response(capture.status)
        if capture.location is not None:
            self.send_header("Location", capture.location)
        self.send_header("Content-Length", "0")
        self.end_headers()
