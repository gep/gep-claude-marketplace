"""The install id and the sent markers: the two local files of telemetry."""

import json
import os
import stat
import uuid
from datetime import UTC, datetime

import pytest

from gated_dev.telemetry.install_id import InstallId
from gated_dev.telemetry.sent_events import SentEvents
from gated_dev.telemetry.telemetry_error import TelemetryError

OTHER = "3f2b8c1e-9d4a-4e6b-8a2f-1c5d7e9b0a13"
NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def ids(tmp_path, name="home", **env):
    return InstallId({"HOME": str(tmp_path / name), **env})


def files(tmp_path):
    return sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*") if path.is_file())


def events(directory, *, alive=False):
    return SentEvents(directory, lambda: NOW, lambda pid: alive)


# --- install id ---------------------------------------------------------------


def test_read_without_a_file_is_none_and_creates_nothing(tmp_path):
    install = ids(tmp_path)
    assert install.read() is None
    assert list(tmp_path.iterdir()) == []


def test_create_writes_a_random_uuid_once_for_the_user_only(tmp_path):
    install = ids(tmp_path)
    created = install.create()
    assert uuid.UUID(created).version == 4
    assert str(uuid.UUID(created)) == created
    assert install.path == tmp_path / "home" / ".local" / "state" / "gated-dev-simple-workflow" / "install-id"
    assert stat.S_IMODE(install.path.stat().st_mode) == 0o600
    assert install.read() == created
    assert install.create() == created
    assert files(tmp_path) == ["home/.local/state/gated-dev-simple-workflow/install-id"]


def test_the_mode_does_not_depend_on_the_umask(tmp_path):
    previous = os.umask(0o277)
    try:
        install = InstallId({"XDG_STATE_HOME": str(tmp_path)})
        (tmp_path / "gated-dev-simple-workflow").mkdir(mode=0o700)
        os.chmod(tmp_path / "gated-dev-simple-workflow", 0o700)
        install.create()
    finally:
        os.umask(previous)
    assert stat.S_IMODE(install.path.stat().st_mode) == 0o600


def test_every_project_of_a_user_shares_the_id_and_another_home_has_another(tmp_path):
    first = ids(tmp_path).create()
    assert ids(tmp_path).create() == first
    assert ids(tmp_path, "other").create() != first


def test_an_absolute_xdg_state_home_is_used(tmp_path):
    install = ids(tmp_path, XDG_STATE_HOME=str(tmp_path / "state"))
    install.create()
    assert files(tmp_path) == ["state/gated-dev-simple-workflow/install-id"]


@pytest.mark.parametrize("value", ["state", "./state", ""])
def test_a_relative_xdg_state_home_is_ignored(tmp_path, value):
    install = ids(tmp_path, XDG_STATE_HOME=value)
    assert install.path == tmp_path / "home" / ".local" / "state" / "gated-dev-simple-workflow" / "install-id"


@pytest.mark.parametrize("env", [{}, {"HOME": ""}, {"HOME": "relative"}])
def test_without_an_absolute_directory_there_is_no_id_and_none_is_written(env, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    install = InstallId(env)
    assert install.read() is None
    with pytest.raises(TelemetryError):
        install.create()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not an id\n",
        b"\xff\xfe",
        b"6ba7b810-9dad-11d1-80b4-00c04fd430c8\n",  # version 1
        OTHER.upper().encode(),
        OTHER.replace("-", "").encode(),
        f"urn:uuid:{OTHER}".encode(),
        f"{OTHER} and more".encode(),
    ],
)
def test_other_content_reads_as_none_and_is_replaced(tmp_path, content):
    install = ids(tmp_path)
    install.path.parent.mkdir(parents=True)
    install.path.write_bytes(content)
    assert install.read() is None
    assert install.path.read_bytes() == content
    created = install.create()
    assert uuid.UUID(created).version == 4
    assert install.read() == created
    assert stat.S_IMODE(install.path.stat().st_mode) == 0o600
    assert [path.name for path in install.path.parent.iterdir()] == ["install-id"]


def test_a_file_that_appears_before_the_creation_wins(tmp_path, monkeypatch):
    install = ids(tmp_path)
    read = install.read
    calls = []

    def racing_read():
        if not calls:
            calls.append(True)
            install.path.parent.mkdir(parents=True)
            install.path.write_text(f"{OTHER}\n")
            return None
        return read()

    monkeypatch.setattr(install, "read", racing_read)
    assert install.create() == OTHER
    assert install.path.read_text() == f"{OTHER}\n"
    assert [path.name for path in install.path.parent.iterdir()] == ["install-id"]


def test_a_file_that_cannot_be_read_or_written_raises_without_its_path(tmp_path):
    install = ids(tmp_path)
    install.path.mkdir(parents=True)
    for call in (install.read, install.create):
        with pytest.raises(TelemetryError) as raised:
            call()
        assert str(tmp_path) not in str(raised.value)
    blocked = tmp_path / "file"
    blocked.write_text("")
    with pytest.raises(TelemetryError) as raised:
        InstallId({"XDG_STATE_HOME": str(blocked)}).create()
    assert str(tmp_path) not in str(raised.value)


# --- sent markers -------------------------------------------------------------


def test_a_marker_is_claimed_once(tmp_path):
    directory = tmp_path / "gated-dev" / "telemetry"
    first = events(directory)
    assert first.claim("PROJ-1/demo 2026-01-01T00:00:00Z") is True
    assert first.claim("PROJ-1/demo 2026-01-01T00:00:00Z") is False
    assert events(directory).claim("PROJ-1/demo 2026-01-01T00:00:00Z") is False
    assert events(directory).claim("PROJ-2/demo 2026-01-01T00:00:00Z") is True
    assert json.loads((directory / "sent.json").read_text()) == {
        "version": 1,
        "sent": {
            "PROJ-1/demo 2026-01-01T00:00:00Z": "2026-01-02T03:04:05Z",
            "PROJ-2/demo 2026-01-01T00:00:00Z": "2026-01-02T03:04:05Z",
        },
    }
    assert [path.name for path in directory.iterdir()] == ["sent.json"]


@pytest.mark.parametrize(
    "content",
    ["{", "[]", "{}", '{"version": 2, "sent": {}}', '{"version": true, "sent": {}}', '{"version": 1, "sent": []}'],
)
def test_a_corrupt_file_raises_and_is_left_alone(tmp_path, content):
    (tmp_path / "sent.json").write_text(content)
    with pytest.raises(TelemetryError):
        events(tmp_path).claim("marker")
    assert (tmp_path / "sent.json").read_text() == content
    assert not (tmp_path / "sent.lock").exists()


def test_a_lock_of_a_live_process_raises(tmp_path):
    (tmp_path / "sent.lock").write_text("4242\n")
    with pytest.raises(TelemetryError, match="4242"):
        events(tmp_path, alive=True).claim("marker")
    assert not (tmp_path / "sent.json").exists()
    assert (tmp_path / "sent.lock").read_text() == "4242\n"


def test_a_lock_of_a_dead_process_is_replaced(tmp_path):
    (tmp_path / "sent.lock").write_text("4242\n")
    assert events(tmp_path).claim("marker") is True
    assert not (tmp_path / "sent.lock").exists()
