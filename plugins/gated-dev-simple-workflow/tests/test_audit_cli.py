"""`maint.py audit`: the Markdown table over the run records of `origin/<base>`, in process against a MaintRepo."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gd_testkit import GD, HISTORY
from gd_testkit.audit_record import AuditRecord
from gd_testkit.flow_clock import FlowClock
from gd_testkit.maint_repo import MaintRepo

HEADER = ["| Step | Runs | Time | Tokens in / out | Changed | Result |", "| --- | --- | --- | --- | --- | --- |"]
DESIGN = "# Design\n\n## Recommendation\n\nConcept B\n"
MAINTENANCE = GD / "skills" / "ticket" / "references" / "maintenance.md"


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    return MaintRepo(tmp_path)


def add(repo, number: int, record: AuditRecord | str | None = None, *, design: str | None = None, v1: bool = False) -> None:
    """Commits and pushes `PROJ-<number>` with its run.json (and design.md), one hour after the previous number."""
    key = f"PROJ-{number}"
    record = AuditRecord(key) if record is None else record
    text = record if isinstance(record, str) else record.v1_text() if v1 else record.text()
    at = datetime(2026, 11, 1, tzinfo=UTC) + timedelta(hours=number)
    files = ("ticket.md", "run.json", *(["design.md"] if design is not None else []))
    repo.add_ticket(key, files, at=at, push=False)
    if design is not None:
        repo.change_file(key, "design.md", design, at=at, push=False)
    repo.change_file(key, "run.json", text, at=at)


def maint(repo, *argv: str):
    """Runs the CLI in `repo`; returns the exit code, the stdout lines and the stderr lines."""
    out: list[str] = []
    err: list[str] = []
    code = MaintCli.main(
        [*argv, "--cwd", str(repo.root)],
        env={},
        run=repo.run,
        gh_run=lambda *args, **kwargs: pytest.fail("audit asks gh nothing"),
        now=FlowClock().now,
        is_alive=lambda pid: False,
        out=out.append,
        err=err.append,
    )
    return code, out, err


def rows(repo, *argv: str) -> dict[str, list[str]]:
    """`{step: [runs, time, tokens, changed, result]}` of the printed table."""
    code, out, _ = maint(repo, "audit", *argv)
    assert (code, out[:2]) == (0, HEADER)
    return {cells[0]: cells[1:] for cells in (line.strip("| ").split(" | ") for line in out[2:])}


def test_the_table_of_a_small_repository(repo):
    stages = [{"stage": "spec", "tokens": {"input": 1000, "output": 200}}, "design", "plan", {"stage": "dev", "tier": "workhorse"}, "review"]
    heavy = AuditRecord(
        "PROJ-1",
        stages=stages,
        mode="heavy",
        design={"ran": True, "concept": "A", "revisions": 1, "autoApproved": False},
        decisions={"count": 2, "byStage": {"spec": 2}},
        findings=[AuditRecord().finding(important=1)],
    )
    medium = AuditRecord(
        "PROJ-2",
        stages=["plan", {"stage": "dev", "tier": "pawn"}, {"stage": "dev", "tier": "workhorse"}, "review"],
        devTierHistory=[{"from": "pawn", "to": "workhorse"}],
    )
    add(repo, 1, heavy, design=DESIGN)
    add(repo, 2, medium)
    code, out, err = maint(repo, "audit")
    assert (code, err) == (0, [])
    assert out == [
        *HEADER,
        "| stage spec | 1 | 0h 10m | 1000 / 200 | decisions 2 | changed |",
        "| stage design | 1 | 0h 10m | unknown | other concept 1, revisions 1 | changed |",
        "| stage plan | 2 | 0h 20m | unknown | - | not measured |",
        "| stage dev | 3 | 0h 30m | unknown | - | not measured |",
        "| stage review | 2 | 0h 20m | unknown | critical 0, important 1, minor 0, rounds 2 | changed |",
        "| mode heavy | 1 | 0h 50m | 1000 / 200 + unknown | raised from 0, raised to 0 | too few runs |",
        "| mode medium | 1 | 0h 40m | unknown | raised from 0, raised to 0 | too few runs |",
        "| tier workhorse | 2 | 0h 20m | unknown | promoted from 0, promoted to 1, demoted from 0, demoted to 0 | changed |",
        "| tier pawn | 1 | 0h 10m | unknown | promoted from 1, promoted to 0, demoted from 0, demoted to 0 | changed |",
    ]


def test_a_never_finding_review_is_no_effect_from_the_default_window_on(repo):
    for number in range(1, 10):
        add(repo, number)
    assert rows(repo)["stage review"] == ["9", "1h 30m", "unknown", "critical 0, important 0, minor 0, rounds 9", "too few runs"]
    add(repo, 10)
    assert rows(repo)["stage review"] == ["10", "1h 40m", "unknown", "critical 0, important 0, minor 0, rounds 10", "no-effect"]


def test_a_never_finding_review_is_no_effect_from_the_given_window_on(repo):
    add(repo, 1)
    add(repo, 2)
    assert rows(repo, "--window", "3")["stage review"][4] == "too few runs"
    add(repo, 3)
    assert rows(repo, "--window", "3")["stage review"][4] == "no-effect"


def test_the_window_takes_the_newest_tickets(repo):
    add(repo, 1, AuditRecord("PROJ-1", findings=[AuditRecord().finding(critical=1)]))
    add(repo, 2)
    add(repo, 3)
    assert rows(repo, "--window", "2")["stage review"][4] == "no-effect"
    assert rows(repo, "--window", "3")["stage review"][4] == "changed"


def test_without_tickets_the_table_is_its_header(repo):
    assert maint(repo, "audit") == (0, HEADER, [])


def test_version_1_records_are_unknown_and_never_no_effect(repo):
    for number in range(1, 4):
        add(repo, number, v1=True)
    table = rows(repo, "--window", "2")
    assert table["stage review"] == ["unknown", "unknown", "unknown", "critical 0, important 0, minor 0, rounds 3", "unknown"]
    assert table["mode medium"] == ["2", "unknown", "unknown", "raised from 0, raised to 0", "unknown"]
    assert table["stage dev"] == ["unknown", "unknown", "unknown", "-", "not measured"]
    assert "no-effect" not in [cells[4] for cells in table.values()]


def test_an_unreadable_record_is_skipped_with_a_warning(repo):
    add(repo, 1)
    add(repo, 2, "{}\n")
    add(repo, 3, "not JSON\n")
    add(repo, 4)
    code, out, err = maint(repo, "audit")
    assert code == 0
    assert next(line for line in out if line.startswith("| stage review ")).startswith("| stage review | 2 |")
    assert len(err) == 2
    assert err[0].startswith("warning: PROJ-3: run.json not read (invalid JSON: ")
    assert err[1] == "warning: PROJ-2: run.json not read (missing version)"


def test_only_records_of_the_base_branch_of_the_remote_are_read(repo):
    repo.git("checkout", "-q", "-b", "PROJ-1/work")
    repo.add_ticket("PROJ-1", push=False)
    repo.change_file("PROJ-1", "run.json", AuditRecord("PROJ-1").text(), push=False)
    repo.git("push", "-q", "origin", "PROJ-1/work")
    repo.git("checkout", "-q", "main")
    repo.add_ticket("PROJ-2", push=False)  # on the local base branch only
    directory = repo.root / repo.TICKETS / "PROJ-3"
    directory.mkdir(parents=True)
    (directory / "run.json").write_text(AuditRecord("PROJ-3").text())  # in the working tree only
    assert maint(repo, "audit") == (0, HEADER, [])


def test_the_log_and_the_local_state_are_not_read(repo):
    add(repo, 1)
    log = repo.root / "docs" / "workflow" / "maint" / "log.json"
    log.parent.mkdir(parents=True)
    log.write_text("not JSON\n")
    repo.git("add", "--", "docs/workflow/maint/log.json")
    repo.git("commit", "-q", "-m", "docs: a broken log")
    repo.git("push", "-q", "origin", "main")
    state = repo.root / ".git" / "gated-dev" / "maint" / "state.json"
    state.parent.mkdir(parents=True)
    state.write_text("not JSON\n")
    assert "stage review" in rows(repo)


def test_nothing_is_written(repo):
    add(repo, 1, design=DESIGN)
    before = _snapshot(repo)
    assert maint(repo, "audit")[0] == 0
    assert _snapshot(repo) == before


def _snapshot(repo) -> dict[str, str]:
    """A digest of every file of the repository, its git common directory included."""
    return {str(path.relative_to(repo.root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(repo.root.rglob("*")) if path.is_file()}


@pytest.mark.parametrize("argv", [["audit", "--window", "0"], ["audit", "--window", "-1"], ["audit", "--window", "x"], ["audit", "--window"]])
def test_a_window_that_is_no_positive_integer_is_a_usage_error(repo, argv):
    code, out, _ = maint(repo, *argv)
    assert code == 2
    assert json.loads(out[0])["outcome"] == "usage"
    assert "--window" in json.loads(out[0])["message"]


@pytest.mark.parametrize("argv", [["status"], ["due"], ["corpus", "--kind", "retro"]])
def test_window_applies_to_audit_only(repo, argv):
    code, out, _ = maint(repo, *argv, "--window", "3")
    assert code == 2
    assert "--window does not apply" in json.loads(out[0])["message"]


@pytest.mark.parametrize("option", [["--kind", "retro"], ["--fetch"]])
def test_audit_takes_no_other_option(repo, option):
    assert maint(repo, "audit", *option)[0] == 2


def test_an_error_is_json_like_for_every_command(repo):
    repo.git("update-ref", "-d", "refs/remotes/origin/main")
    code, out, _ = maint(repo, "audit")
    assert code == 1
    assert json.loads(out[0])["outcome"] == "error"


def test_the_usage_and_the_reference_name_the_command():
    assert "audit   [--window N]" in MaintCli.USAGE
    assert "Markdown table" in MaintCli.USAGE
    text = MAINTENANCE.read_text(encoding="utf-8")
    assert "| `audit [--window N]` |" in text
    assert "\n## The audit\n" in text
    section = text.split("\n## The audit\n")[1].split("\n## ")[0]
    for result in ("`not measured`", "`changed`", "`unknown`", "`too few runs`", "`no-effect`"):
        assert result in section, result
    for column in ("Step", "Runs", "Time", "Tokens in / out", "Changed", "Result"):
        assert column in section, column


def test_the_readme_names_the_command_and_the_part_of_the_report():
    text = (GD / "README.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| Maintenance CLI (`scripts/maint.py`) |"))
    assert "`audit`" in row
    retrospective = text.split("\n### Retrospective\n")[1].split("\n### ")[0]
    for needle in ("`Scaffolding`", "maint.py audit [--window N]", "scripts/maint.py audit", "(skills/ticket/references/maintenance.md#the-audit)"):
        assert needle in retrospective, needle


def test_the_root_claude_md_names_the_audit():
    text = (GD.parents[1] / "CLAUDE.md").read_text(encoding="utf-8")
    for needle in ("`audit`", "`scripts/gated_dev/audit/`", "`## Scaffolding`", "`docs/scaffolding-review.md`"):
        assert needle in text, needle


def test_the_description_names_the_audit():
    description = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["description"]
    assert "changed nothing lately (maint.py audit), as suggestions only" in description


def test_the_history_records_the_decisions_under_a_month():
    text = HISTORY.read_text(encoding="utf-8")
    assert "\n### Scaffolding audit (December 2026)\n" in text
    notes = text.split("\n### Scaffolding audit (December 2026)\n")[1].split("\n### ")[0]
    for needle in ("nothing is switched off", "per step", "Version 1", "`design.md`", "config proposals"):
        assert needle in notes, needle
