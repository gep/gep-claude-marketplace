"""An HTTPS handler that speaks plain HTTP, so tests run real `urllib` without a certificate."""

import http.client
import urllib.request
from typing import Any


class PlainHttps(urllib.request.HTTPSHandler):
    def https_open(self, req: Any) -> Any:
        return self.do_open(http.client.HTTPConnection, req)
