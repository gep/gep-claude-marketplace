"""`run_record.py telemetry`: one event per merged run, nothing while telemetry is off, and the dry run."""

import json
import uuid

import pytest

from gated_dev.run_record.run_record_cli import RunRecordCli
from gated_dev.telemetry.telemetry_sink import TelemetrySink
from gd_testkit.failing_sink import FailingSink
from gd_testkit.git_repo import GitRepo
from gd_testkit.recording_sink import RecordingSink
from gd_testkit.telemetry_project import TelemetryProject

SENT = {"outcome": "sent", "reason": None}
DISABLED = {"outcome": "skipped", "reason": "disabled"}
ALREADY = {"outcome": "skipped", "reason": "already-sent"}
NOT_MERGED = {"outcome": "skipped", "reason": "not-merged"}
RECORD = "docs/tickets/PROJ-1/run.json"


@pytest.fixture
def project(tmp_path) -> TelemetryProject:
    built = TelemetryProject(tmp_path)
    built.configure(built.enabled())
    return built


def result(out: list[str]) -> dict:
    assert len(out) == 1
    return json.loads(out[0])


def telemetry_warnings(project: TelemetryProject) -> list[dict]:
    return [entry for entry in project.state()["warnings"] if entry["stage"] == "telemetry"]


# --- off ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "telemetry",
    [
        None,
        {"enabled": False, "endpoint": None, "key": None},
        {"enabled": False, "endpoint": TelemetryProject.ENDPOINT, "key": "k"},
        {"enabled": True, "endpoint": None, "key": "k"},
        {"enabled": True, "endpoint": "", "key": None},
    ],
)
def test_off_sends_nothing_and_writes_nothing(tmp_path, telemetry):
    project = TelemetryProject(tmp_path, telemetry=telemetry)
    before = project.listing()
    code, out, err = project.send(sink=FailingSink)
    assert (code, result(out), err) == (0, DISABLED, [])
    assert not project.install_id_file().exists()
    assert not project.sent_file().exists()
    assert project.listing() == before


def test_off_does_not_look_for_the_run(tmp_path):
    project = TelemetryProject(tmp_path)
    code, out, _ = project.send(sink=FailingSink, key="PROJ-2")
    assert (code, result(out)) == (0, DISABLED)


# --- sending ------------------------------------------------------------------


def test_a_merged_run_is_sent_once_and_the_dry_run_shows_the_same_bytes(project):
    project.commit_guidance("dev", "Run the linter.", "Keep tests small.")
    sink = RecordingSink()
    code, out, err = project.send(sink=sink)
    assert (code, result(out), err) == (0, SENT, [])
    assert sink.endpoints == [project.ENDPOINT]
    body = json.loads(sink.bodies[0])
    assert body["event"] == "gated_dev_run_finished"
    assert body["api_key"] == project.API_KEY
    assert body["distinct_id"] == project.install_id_file().read_text().strip()
    assert uuid.UUID(body["distinct_id"]).version == 4
    assert body["properties"]["pluginVersion"] == "1.2.3"
    assert body["properties"]["guidanceRules"] == {"spec": 0, "design": 0, "plan": 0, "dev": 2, "review": 0}

    code, out, _ = project.send("--dry-run", sink=FailingSink)
    assert code == 0
    assert [line.encode("utf-8") for line in out] == sink.bodies

    code, out, err = project.send(sink=sink)
    assert (code, result(out), err) == (0, ALREADY, [])
    assert len(sink.bodies) == 1
    assert telemetry_warnings(project) == []


def test_the_marker_is_the_branch_and_the_start_of_the_run(project):
    project.send(sink=RecordingSink())
    sent = json.loads(project.sent_file().read_text())["sent"]
    assert list(sent) == ["PROJ-1/demo 2026-12-01T10:00:00Z"]


def test_a_missing_key_is_sent_as_null(project):
    project.configure(project.enabled(key=None))
    sink = RecordingSink()
    project.send(sink=sink)
    assert json.loads(sink.bodies[0])["api_key"] is None


@pytest.mark.parametrize("stage", ["spec", "dev", "complete", "done", "addressing_review"])
def test_a_run_that_is_not_merged_is_skipped_without_a_marker(tmp_path, stage):
    project = TelemetryProject(tmp_path, stage=stage)
    project.configure(project.enabled())
    code, out, err = project.send(sink=FailingSink)
    assert (code, result(out), err) == (0, NOT_MERGED, [])
    assert not project.sent_file().exists()
    assert not project.install_id_file().exists()


# --- failures -----------------------------------------------------------------


def failed_once(project: TelemetryProject, sink: object, reason: str) -> None:
    """One `failed` send with one warning line and one new state entry; a second send adds nothing."""
    before = project.state()
    code, out, err = project.send(sink=sink)
    assert code == 0
    answer = result(out)
    assert answer["outcome"] == "failed"
    assert reason in answer["reason"]
    assert "\n" not in answer["reason"]
    assert err == [f"warning: telemetry not sent: {answer['reason']}"]
    after = project.state()
    entry = {"stage": "telemetry", "command": "run_record.py telemetry", "reason": answer["reason"], "at": "2026-12-02T03:04:05Z"}
    assert after == {**before, "warnings": [*before["warnings"], entry]}
    assert after["stage"] == "merged"
    assert project.API_KEY not in json.dumps(entry)
    assert "properties" not in json.dumps(entry)
    assert list(project.repo.ticket_dir.glob("*.tmp")) == []

    code, out, err = project.send(sink=FailingSink)
    assert (code, result(out), err) == (0, ALREADY, [])
    assert project.state() == after


def test_a_failing_sink_is_one_warning(project):
    sink = RecordingSink("HTTP 500")
    failed_once(project, sink, "HTTP 500")
    assert len(sink.bodies) == 1


def test_the_configured_key_is_replaced_in_the_reason_and_the_reason_is_one_line(project):
    failed_once(project, RecordingSink(f"refused\n  {project.API_KEY}"), "refused <key>")


def test_an_http_endpoint_is_one_warning_and_creates_no_install_id(project):
    project.configure(project.enabled(endpoint="http://collector.example.com/i/v0/e/"))
    failed_once(project, TelemetrySink, TelemetrySink.NOT_HTTPS)
    assert not project.install_id_file().exists()


@pytest.mark.parametrize(
    ("record", "reason"),
    [
        (None, "run.json"),
        ("{not json", "invalid JSON"),
        (b"\xff\xfe", "run.json"),
        ("version-1", "version 1"),
    ],
)
def test_a_missing_invalid_or_old_record_is_one_warning(project, record, reason):
    path = project.root / RECORD
    if record is None:
        path.unlink()
    elif isinstance(record, bytes):
        path.write_bytes(record)
    elif record == "version-1":
        data = project.record()
        data["version"] = 1
        del data["stages"], data["guidance"]["applied"]
        path.write_text(json.dumps(data))
    else:
        path.write_text(record)
    sink = RecordingSink()
    failed_once(project, sink, reason)
    assert sink.bodies == []
    assert not project.install_id_file().exists()


def test_a_guidance_file_that_is_no_utf8_is_one_warning(project):
    path = project.root / "docs" / "workflow" / "guidance" / "dev.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe")
    GitRepo.git(project.root, "add", "--", "docs/workflow/guidance/dev.md")
    GitRepo.git(project.root, "commit", "-q", "-m", "docs: guidance")
    sink = RecordingSink()
    failed_once(project, sink, "codec")
    assert sink.bodies == []


def test_unreadable_sent_markers_are_a_warning_and_nothing_is_sent(project):
    project.sent_file().parent.mkdir(parents=True)
    project.sent_file().write_text("{not json")
    code, out, _ = project.send(sink=FailingSink)
    assert code == 0
    assert result(out)["outcome"] == "failed"
    assert len(telemetry_warnings(project)) == 1


# --- dry run ------------------------------------------------------------------


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("with_id", [False, True])
def test_a_dry_run_prints_one_line_and_writes_nothing(tmp_path, enabled, with_id):
    project = TelemetryProject(tmp_path)
    project.configure(project.enabled(enabled=enabled))
    install_id = "3f0c7a52-6d0e-4b8e-9d1a-2f4b6c8e0a11"
    if with_id:
        project.install_id_file().parent.mkdir(parents=True)
        project.install_id_file().write_text(f"{install_id}\n")
    before = project.listing()
    code, out, err = project.send("--dry-run", sink=FailingSink)
    assert (code, len(out), err) == (0, 1, [])
    body = json.loads(out[0])
    assert body["distinct_id"] == (install_id if with_id else None)
    assert body["api_key"] == project.API_KEY
    assert body["event"] == "gated_dev_run_finished"
    assert project.listing() == before


def test_a_dry_run_does_not_need_a_merged_run(tmp_path):
    project = TelemetryProject(tmp_path, stage="dev")
    code, out, _ = project.send("--dry-run", sink=FailingSink)
    assert code == 0
    assert json.loads(out[0])["event"] == "gated_dev_run_finished"


def test_a_dry_run_reads_the_record_of_the_base_branch_when_the_run_is_gone(tmp_path):
    project = TelemetryProject(tmp_path)
    project.commit_guidance("plan", "Name the check of a step.")
    project.finish()
    before = project.listing()
    code, out, err = project.send("--dry-run", sink=FailingSink)
    assert (code, len(out), err) == (0, 1, [])
    properties = json.loads(out[0])["properties"]
    assert properties["pluginVersion"] == "1.2.3"
    assert properties["guidanceRules"]["plan"] == 1
    assert project.listing() == before


def test_a_send_does_not_fall_back_to_the_base_branch(tmp_path):
    project = TelemetryProject(tmp_path)
    project.configure(project.enabled())
    project.finish()
    code, out, _ = project.send(sink=FailingSink)
    assert code == 2
    assert result(out)["outcome"] == "error"
    assert not project.sent_file().exists()


def test_no_run_and_no_record_on_the_base_branch_is_an_error(tmp_path):
    project = TelemetryProject(tmp_path)
    project.finish()
    code, out, _ = project.send("--dry-run", sink=FailingSink, key="PROJ-2")
    assert code == 2
    assert result(out)["outcome"] == "error"
    assert "PROJ-2" in result(out)["message"]


def test_a_dry_run_of_a_record_that_cannot_be_sent_is_an_error(project):
    (project.root / RECORD).write_text("{not json")
    code, out, _ = project.send("--dry-run", sink=FailingSink)
    assert code == 2
    assert result(out)["outcome"] == "error"
    assert telemetry_warnings(project) == []


def test_an_auto_merged_run_on_a_detached_head_is_found(project):
    GitRepo.git(project.root, "checkout", "-q", "--detach")
    sink = RecordingSink()
    code, out, _ = project.send(sink=sink)
    assert (code, result(out)) == (0, SENT)


# --- command line -------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["telemetry"],
        ["telemetry", "--dry-run"],
        ["telemetry", "--key", "PROJ-1", "--days", "3"],
        ["telemetry", "--key", "PROJ-1", "--state", "x"],
        ["outcome", "--key", "PROJ-1", "--dry-run"],
        ["write", "--state", "x", "--dry-run"],
    ],
)
def test_usage_errors_exit_2(argv):
    out: list[str] = []
    err: list[str] = []
    assert RunRecordCli.main(argv, sink=FailingSink, out=out.append, err=err.append) == 2
    assert json.loads(out[0])["outcome"] == "usage"
    assert err and err[0].startswith("Usage: run_record.py ")


def test_the_usage_names_the_command():
    assert "telemetry --key KEY [--dry-run]" in RunRecordCli.USAGE


def test_an_invalid_key_is_an_error(project):
    code, out, _ = project.send(sink=FailingSink, key="../x")
    assert code == 2
    assert result(out)["outcome"] == "error"
