"""The HTTPS transport of an event."""

import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence

from gated_dev.telemetry.no_redirect import NoRedirect
from gated_dev.telemetry.telemetry_error import TelemetryError


class TelemetrySink:
    """Posts one JSON body to `endpoint`, an `https` URL with a host: one request, no retry, no redirect.

    Every failure is a `TelemetryError` with a fixed category. No category holds the endpoint, the body or the text of an
    underlying exception (which may quote the URL). `handlers` are added to the `urllib` opener.
    """

    TIMEOUT = 2.0
    USER_AGENT = "gated-dev-simple-workflow"
    NOT_HTTPS = "the endpoint is not an https URL"
    REDIRECTS = range(300, 400)

    def __init__(self, endpoint: str, handlers: Sequence[urllib.request.BaseHandler] = ()) -> None:
        try:
            parts = urllib.parse.urlsplit(endpoint)
            host, _ = parts.hostname, parts.port  # `port` raises for one that is no number
        except ValueError:
            raise TelemetryError(self.NOT_HTTPS) from None
        if parts.scheme != "https" or not host:
            raise TelemetryError(self.NOT_HTTPS)
        self.endpoint = endpoint
        self.handlers = tuple(handlers)

    def post(self, body: bytes) -> None:
        """Sends `body`; returns or raises within `TIMEOUT` seconds in total.

        The `urllib` timeout bounds one socket operation and does not cover DNS, so the request runs in a daemon thread
        that is joined for `TIMEOUT`.
        """
        failures: list[str | None] = []
        thread = threading.Thread(target=self._request, args=(body, failures), daemon=True)
        thread.start()
        thread.join(self.TIMEOUT)
        if thread.is_alive():
            raise TelemetryError(self._timed_out())
        if not failures:
            raise TelemetryError("network error (no answer)")
        if failures[0] is not None:
            raise TelemetryError(failures[0])

    def _request(self, body: bytes, failures: list[str | None]) -> None:
        """The thread's work: appends None on success, the category otherwise."""
        try:
            request = urllib.request.Request(
                self.endpoint,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": self.USER_AGENT},
                method="POST",
            )
            opener = urllib.request.build_opener(NoRedirect(), *self.handlers)
            with opener.open(request, timeout=self.TIMEOUT):
                pass
        except urllib.error.HTTPError as error:
            error.close()
            status = error.code
            failures.append(f"redirect (HTTP {status}) not followed" if status in self.REDIRECTS else f"HTTP {status}")
        except urllib.error.URLError as error:
            failures.append(self._network(error.reason if isinstance(error.reason, Exception) else error))
        except Exception as error:  # noqa: BLE001 - only the class name leaves the thread; a traceback could quote the URL
            failures.append(self._network(error))
        else:
            failures.append(None)

    def _network(self, error: BaseException) -> str:
        return self._timed_out() if isinstance(error, TimeoutError) else f"network error ({type(error).__name__})"

    def _timed_out(self) -> str:
        return f"timed out after {self.TIMEOUT:g} s"
