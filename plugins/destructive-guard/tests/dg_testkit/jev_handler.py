"""The HTTP handler of JevMock: records each request on the mock and sends its next scripted answer."""

import json
from http.server import BaseHTTPRequestHandler
from typing import Any


class JevHandler(BaseHTTPRequestHandler):
    """Serves one request; the mock is `self.server.mock`."""

    def log_message(self, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        mock = self.server.mock
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        with mock._lock:
            mock.bodies.append(body)
            mock.headers.append({k.lower(): v for k, v in self.headers.items()})
            a = dict(mock._answers[min(len(mock.bodies), len(mock._answers)) - 1])
        if a["kind"] == "hang":
            mock._release.wait(mock.HANG_MAX_SECONDS)
            self.close_connection = True
            return
        if a["kind"] == "status":
            self.send_response(a["status"])
            if a["retry_after"] is not None:
                self.send_header("retry-after", a["retry_after"])
            self.send_header("content-length", "0")
            self.end_headers()
            return
        if a["kind"] == "malformed":
            payload = b"{"
        elif a["kind"] == "raw":
            payload = json.dumps(a["body"]).encode()
        else:
            payload = json.dumps(
                {
                    "answers": {a["question"]: {"type": "choice", "probabilities": a["probs"]}},
                    "usage": a["usage"] or {"input_tokens": 1000, "output_tokens": 10},
                }
            ).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
