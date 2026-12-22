"""The HTTPS transport, against local servers only."""

import json
import socket
import threading
import time
import urllib.request

import pytest

from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_sink import TelemetrySink
from gd_testkit.capture_server import CaptureServer
from gd_testkit.plain_https import PlainHttps

BODY = json.dumps({"api_key": "example-key", "event": "demo", "properties": {"mode": "light"}}).encode()
QUERY = "?token=example-token"


def sink(endpoint, *, plain=True):
    """A sink that ignores the developer's proxy settings; `plain` speaks HTTP to the local server."""
    handlers = [urllib.request.ProxyHandler({})]
    return TelemetrySink(endpoint, handlers=[*handlers, PlainHttps()] if plain else handlers)


def failure(endpoint, **options):
    """The text of the error a post to `endpoint` raises, checked to hold nothing of the request."""
    with pytest.raises(TelemetryError) as raised:
        sink(endpoint, **options).post(BODY)
    text = str(raised.value)
    for secret in (endpoint, "127.0.0.1", "example-token", "example-key", BODY.decode()):
        assert secret not in text
    assert "\n" not in text
    return text


def listener():
    """A listening socket on a free local port."""
    server = socket.create_server(("127.0.0.1", 0))
    return server, f"https://127.0.0.1:{server.getsockname()[1]}/i/v0/e/{QUERY}"


def test_a_post_sends_the_body_to_the_configured_path_and_query():
    with CaptureServer() as server:
        sink(server.url(f"/i/v0/e/{QUERY}")).post(BODY)
        [request] = server.requests
    assert request["method"] == "POST"
    assert request["path"] == f"/i/v0/e/{QUERY}"
    assert request["body"] == BODY
    headers = {name.lower(): value for name, value in request["headers"].items()}
    assert headers["content-type"] == "application/json"
    assert headers["user-agent"] == "gated-dev-simple-workflow"


def test_an_http_error_is_one_request_and_names_the_status():
    with CaptureServer(status=500) as server:
        assert failure(server.url(f"/i/v0/e/{QUERY}")) == "HTTP 500"
        assert len(server.requests) == 1


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_not_followed(status):
    with CaptureServer() as target:
        with CaptureServer(status=status, location=f"{target.url('/second').replace('https', 'http')}") as server:
            assert failure(server.url(f"/first{QUERY}")) == f"redirect (HTTP {status}) not followed"
            assert [request["path"] for request in server.requests] == [f"/first{QUERY}"]
        assert target.requests == []


def test_a_redirect_to_a_path_of_the_same_server_is_not_followed():
    with CaptureServer(status=307, location="/second") as server:
        assert failure(server.url("/first")) == "redirect (HTTP 307) not followed"
        assert [request["path"] for request in server.requests] == ["/first"]


def test_a_refused_connection_is_a_network_error():
    server, url = listener()
    server.close()
    assert failure(url) == "network error (ConnectionRefusedError)"


def test_a_server_that_never_answers_times_out_within_the_limit():
    server, url = listener()
    with server:
        started = time.monotonic()
        assert failure(url) == "timed out after 2 s"
        assert time.monotonic() - started < 3


def test_the_limit_is_for_the_whole_request_not_one_read():
    """A byte every 0.5 s keeps every socket read within its own timeout."""
    server, url = listener()
    stop = threading.Event()

    def drip():
        connection, _ = server.accept()
        with connection:
            connection.recv(65536)
            for byte in b"HTTP/1.1 200 OK\r\n":
                if stop.wait(0.5):
                    return
                try:
                    connection.sendall(bytes([byte]))
                except OSError:
                    return

    thread = threading.Thread(target=drip, daemon=True)
    with server:
        thread.start()
        try:
            started = time.monotonic()
            assert failure(url) == "timed out after 2 s"
            assert time.monotonic() - started < 3
        finally:
            stop.set()
            thread.join(5)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://127.0.0.1:{port}/i/v0/e/",
        "file:///etc/hosts",
        "ftp://127.0.0.1:{port}/",
        "https://",
        "https:///i/v0/e/",
        "https://:443/",
        "https://[::1/",
        "https://127.0.0.1:port/",
        "collector.example.com/i/v0/e/",
        "//127.0.0.1:{port}/",
        "",
    ],
)
def test_an_endpoint_that_is_not_https_with_a_host_is_refused(endpoint):
    with CaptureServer() as server:
        port = server.url().rsplit(":", 1)[1].split("/")[0]
        with pytest.raises(TelemetryError) as raised:
            sink(endpoint.format(port=port))
        assert str(raised.value) == "the endpoint is not an https URL"
        assert server.requests == []


def test_the_default_handler_never_falls_back_to_plain_http():
    with CaptureServer() as server:
        text = failure(server.url(), plain=False)
        assert text.startswith(("network error (", "timed out after"))
        assert server.requests == []
