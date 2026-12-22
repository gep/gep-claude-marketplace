"""A local HTTP server that records what it is sent."""

import threading
from http.server import ThreadingHTTPServer
from typing import Any, Self

from gd_testkit.capture_handler import CaptureHandler


class CaptureServer:
    """Listens on `127.0.0.1` inside a `with`; every answer has `status`, `location` (a `Location` header) and comes after `delay` seconds.

    `requests` holds `{method, path, headers, body}` of every request, in order.
    """

    def __init__(self, *, status: int = 200, location: str | None = None, delay: float = 0.0) -> None:
        self.status = status
        self.location = location
        self.delay = delay
        self.requests: list[dict[str, Any]] = []
        self._server: ThreadingHTTPServer | None = None

    def __enter__(self) -> Self:
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), CaptureHandler)
        self._server.capture = self
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def __exit__(self, *exception: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def url(self, path: str = "/i/v0/e/") -> str:
        """The `https` URL of `path`, for a sink with a `PlainHttps` handler."""
        return f"https://127.0.0.1:{self._server.server_address[1]}{path}"
