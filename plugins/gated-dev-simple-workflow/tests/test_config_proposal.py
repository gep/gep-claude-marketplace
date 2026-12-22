"""`maint.py config-proposal`: the five keys a bootstrap may propose, shown and written one by one (in process)."""

import json

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gd_testkit.maint_repo import MaintRepo

KEYS = ["setupCommand", "formatCommand", "riskPaths", "modeRules", "design.paths"]
CONFIG = ".claude/gated-dev-simple-workflow/config.json"
LEGACY = ".claude/gated-dev.json"


class Harness:
    """A MaintRepo, its config file and a runner for `maint.py config-proposal`."""

    def __init__(self, tmp_path):
        self.repo = MaintRepo(tmp_path)
        self.file = self.repo.root / CONFIG
        self.proposal_file = tmp_path / "proposal.json"
        self.err: list[str] = []

    @staticmethod
    def template() -> dict:
        from gated_dev.launch.ticket_project import TicketProject

        return json.loads(TicketProject.CONFIG_TEMPLATE.read_text(encoding="utf-8"))

    def config(self, **changes) -> bytes:
        """Writes a config with every key (the template) plus `changes`, in a layout no rewrite would keep; returns its bytes."""
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({**self.template(), **changes}, indent=4))
        return self.file.read_bytes()

    def written(self) -> dict:
        return json.loads(self.file.read_text())

    def propose(self, proposal) -> str:
        self.proposal_file.write_text(proposal if isinstance(proposal, str) else json.dumps(proposal))
        return str(self.proposal_file)

    def run(self, *argv):
        out: list[str] = []
        self.err.clear()

        def unused(*_args, **_kwargs):
            raise AssertionError("config-proposal asks gh nothing")

        code = MaintCli.main(
            ["config-proposal", *argv, "--cwd", str(self.repo.root)], env={}, run=self.repo.run, gh_run=unused, out=out.append, err=self.err.append
        )
        return code, json.loads(out[0]) if out and out[0].startswith("{") else None

    def apply(self, proposal, keys: str):
        return self.run("--proposal", self.propose(proposal), "--apply", keys)


@pytest.fixture
def h(tmp_path) -> Harness:
    return Harness(tmp_path)


def entry(value, *evidence):
    return {"value": value, "evidence": list(evidence) or ["Makefile"]}


FULL = {
    "setupCommand": entry("make setup", "Makefile"),
    "formatCommand": entry("make fmt", "Makefile", ".github/workflows/ci.yml"),
    "riskPaths": entry(["db/**", "infra/**", "db/**"], "#12"),
    "modeRules": entry(["Changes below db/ are heavy."], "db/schema.sql", "#12"),
    "design.paths": entry(["apps/web/**"], "apps/web"),
}


def test_without_a_proposal_it_shows_the_five_keys_and_their_values_and_writes_nothing(h):
    before = h.config(formatCommand="ruff format", design=None)
    code, doc = h.run()
    assert code == 0
    assert (doc["command"], doc["config"], doc["applied"]) == ("config-proposal", str(h.file), [])
    assert [row["key"] for row in doc["keys"]] == KEYS
    rows = {row["key"]: row for row in doc["keys"]}
    assert rows["setupCommand"] == {"key": "setupCommand", "current": None, "proposed": None, "added": [], "evidence": [], "changed": False}
    assert rows["formatCommand"]["current"] == "ruff format"
    assert rows["riskPaths"]["current"] == h.template()["riskPaths"]
    assert rows["design.paths"]["current"] == []
    assert h.file.read_bytes() == before


def test_a_missing_config_file_shows_the_template_defaults_and_is_not_created(h):
    code, doc = h.run()
    assert code == 0
    assert doc["keys"][2]["current"] == h.template()["riskPaths"]
    assert not h.file.exists()


def test_a_missing_or_null_key_takes_the_template_default(h):
    h.file.parent.mkdir(parents=True)
    h.file.write_text(json.dumps({"riskPaths": None}))
    code, doc = h.run()
    assert code == 0
    current = {row["key"]: row["current"] for row in doc["keys"]}
    assert current == {"setupCommand": None, "formatCommand": None, "riskPaths": h.template()["riskPaths"], "modeRules": [], "design.paths": []}


def test_a_proposal_without_apply_shows_the_merged_lists_and_leaves_the_file_byte_identical(h):
    before = h.config(riskPaths=["infra/**", "secrets/**"], setupCommand="make setup")
    code, doc = h.run("--proposal", h.propose(FULL))
    assert code == 0, doc
    rows = {row["key"]: row for row in doc["keys"]}
    assert rows["riskPaths"] == {
        "key": "riskPaths",
        "current": ["infra/**", "secrets/**"],
        "proposed": ["infra/**", "secrets/**", "db/**"],
        "added": ["db/**"],
        "evidence": ["#12"],
        "changed": True,
    }
    assert (rows["setupCommand"]["proposed"], rows["setupCommand"]["changed"]) == ("make setup", False)
    assert (rows["formatCommand"]["proposed"], rows["formatCommand"]["added"], rows["formatCommand"]["changed"]) == ("make fmt", [], True)
    assert rows["design.paths"]["added"] == ["apps/web/**"]
    assert doc["applied"] == []
    assert h.file.read_bytes() == before


def test_a_list_proposal_with_nothing_new_is_unchanged_and_keeps_every_current_entry(h):
    h.config(modeRules=["a", "b"])
    code, doc = h.run("--proposal", h.propose({"modeRules": entry(["b"], "README.md")}))
    row = doc["keys"][3]
    assert (code, row["proposed"], row["added"], row["changed"]) == (0, ["a", "b"], [], False)


def test_apply_writes_exactly_the_named_keys_and_keeps_every_other_value(h):
    h.config(riskPaths=["secrets/**"], modeRules=["a"])
    before = h.written()
    code, doc = h.apply(FULL, "formatCommand,riskPaths")
    assert code == 0, doc
    assert doc["applied"] == ["formatCommand", "riskPaths"]
    assert h.written() == {**before, "formatCommand": "make fmt", "riskPaths": ["secrets/**", "db/**", "infra/**"]}
    assert list(h.written()) == list(before)
    assert doc["keys"][1]["current"] is None
    assert not list(h.file.parent.glob("*.tmp"))


def test_apply_of_every_key(h):
    h.config()
    before = h.written()
    code, doc = h.apply(FULL, ",".join(KEYS))
    assert (code, doc["applied"]) == (0, KEYS)
    after = h.written()
    assert after["design"] == {**before["design"], "paths": ["apps/web/**"]}
    assert (after["setupCommand"], after["modeRules"]) == ("make setup", ["Changes below db/ are heavy."])


@pytest.mark.parametrize("design", [None, "missing"])
def test_apply_of_design_paths_to_a_missing_or_null_design(h, design):
    h.config(design=None)
    if design == "missing":
        data = h.written()
        del data["design"]
        h.file.write_text(json.dumps(data))
    code, doc = h.apply(FULL, "design.paths")
    assert (code, doc["applied"]) == (0, ["design.paths"])
    assert h.written()["design"]["paths"] == ["apps/web/**"]
    code, doc = h.run()
    assert (code, doc["keys"][4]["current"]) == (0, ["apps/web/**"])


def test_apply_to_a_missing_config_file_creates_it_from_the_template(h):
    code, doc = h.apply(FULL, "formatCommand")
    assert (code, doc["applied"], doc["config"]) == (0, ["formatCommand"], str(h.file))
    assert h.written() == {**h.template(), "formatCommand": "make fmt"}
    assert any("created" in line for line in h.err)


def test_apply_adds_the_missing_keys_like_any_other_writing_command(h):
    h.file.parent.mkdir(parents=True)
    h.file.write_text(json.dumps({"autoMerge": True}))
    code, _ = h.apply(FULL, "setupCommand")
    assert code == 0
    assert h.written() == {**h.template(), "autoMerge": True, "setupCommand": "make setup"}


def test_apply_moves_a_legacy_config_file_first(h):
    legacy = h.repo.root / LEGACY
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps({"autoMerge": True}))
    code, doc = h.apply(FULL, "formatCommand")
    assert (code, doc["config"]) == (0, str(h.file))
    assert (h.written()["autoMerge"], h.written()["formatCommand"], legacy.exists()) == (True, "make fmt", False)


def test_apply_writes_through_a_symlinked_config(h, tmp_path):
    h.config()
    real = tmp_path / "shared.json"
    h.file.rename(real)
    h.file.symlink_to(real)
    assert h.apply(FULL, "formatCommand")[0] == 0
    assert h.file.is_symlink()
    assert json.loads(real.read_text())["formatCommand"] == "make fmt"


def test_applying_an_unchanged_key_writes_nothing(h):
    h.file.parent.mkdir(parents=True)
    h.file.write_text('{"setupCommand":"make setup"}')
    code, doc = h.apply(FULL, "setupCommand")
    assert (code, doc["applied"]) == (0, [])
    assert h.file.read_text() == '{"setupCommand":"make setup"}'
    assert h.err == []


@pytest.mark.parametrize(
    ("proposal", "needle"),
    [
        ("{not json", "cannot read"),
        ([], "must be a JSON object"),
        ({"autoMerge": entry(True)}, "autoMerge"),
        ({"setupCommand": "make setup"}, "setupCommand"),
        ({"setupCommand": {"value": "make setup"}}, "setupCommand"),
        ({"setupCommand": {**entry("make setup"), "why": "x"}}, "setupCommand"),
        ({"setupCommand": entry("")}, "setupCommand"),
        ({"setupCommand": entry("  ")}, "setupCommand"),
        ({"setupCommand": entry(["make", "setup"])}, "setupCommand"),
        ({"setupCommand": entry(None)}, "setupCommand"),
        ({"formatCommand": entry("make fmt\nrm -r build")}, "formatCommand"),
        ({"formatCommand": entry("make fmt\n")}, "formatCommand"),
        ({"formatCommand": entry("make fmt\u2028true")}, "formatCommand"),
        ({"formatCommand": entry("make fmt\u001b[2K")}, "formatCommand"),
        ({"formatCommand": {"value": "make fmt", "evidence": ["#12"]}}, "formatCommand"),
        ({"formatCommand": entry("make fmt", "Makefile", "#12")}, "formatCommand"),
        ({"formatCommand": entry("make fmt", "PR#12")}, "formatCommand"),
        ({"setupCommand": entry("make setup", "https://github.com/acme/my-app/pull/12")}, "setupCommand"),
        ({"setupCommand": entry("make setup", "the pull request")}, "setupCommand"),
        ({"setupCommand": entry("make setup", "/etc/profile")}, "setupCommand"),
        ({"setupCommand": entry("make setup", "../Makefile")}, "setupCommand"),
        ({"riskPaths": entry("db/**")}, "riskPaths"),
        ({"riskPaths": entry([""])}, "riskPaths"),
        ({"modeRules": entry([1])}, "modeRules"),
        ({"design.paths": {"value": ["a/**"], "evidence": []}}, "design.paths"),
        ({"design.paths": {"value": ["a/**"], "evidence": "apps/web"}}, "design.paths"),
        ({"design.paths": {"value": ["a/**"], "evidence": [""]}}, "design.paths"),
        ({"design": entry({"paths": ["a/**"]})}, "design"),
    ],
)
def test_an_invalid_proposal_exits_1_and_writes_nothing(h, proposal, needle):
    before = h.config()
    valid = {"riskPaths": entry(["db/**"], "db")} if not isinstance(proposal, dict) or "riskPaths" not in proposal else {}
    if isinstance(proposal, dict):
        proposal = {**valid, **proposal}
    code, doc = h.apply(proposal, "riskPaths")
    assert (code, doc["outcome"]) == (1, "error")
    assert needle in doc["message"]
    assert h.file.read_bytes() == before


def test_a_missing_proposal_file_exits_1(h):
    before = h.config()
    code, doc = h.run("--proposal", str(h.proposal_file), "--apply", "riskPaths")
    assert (code, doc["outcome"]) == (1, "error")
    assert "cannot read" in doc["message"]
    assert h.file.read_bytes() == before


@pytest.mark.parametrize("keys", ["autoMerge", "formatCommand,autoMerge", "formatCommand,design.paths", "design"])
def test_applying_a_key_that_is_unknown_or_not_proposed_writes_nothing(h, keys):
    before = h.config()
    code, doc = h.apply({"formatCommand": entry("make fmt")}, keys)
    assert (code, doc["outcome"]) == (1, "error")
    assert h.file.read_bytes() == before


def test_a_list_key_that_is_not_a_list_in_the_config_is_an_error(h):
    before = h.config(riskPaths="db/**")
    code, doc = h.apply(FULL, "riskPaths")
    assert (code, doc["outcome"]) == (1, "error")
    assert "riskPaths" in doc["message"]
    assert h.file.read_bytes() == before


def test_an_invalid_config_is_reported_and_left_alone(h):
    h.file.parent.mkdir(parents=True)
    h.file.write_text("{not json")
    code, doc = h.apply(FULL, "formatCommand")
    assert (code, doc["outcome"]) == (1, "error")
    assert h.file.read_text() == "{not json"


@pytest.mark.parametrize(
    "argv",
    [["--apply", "formatCommand"], ["--proposal", "p.json", "--apply", ""], ["--proposal", "p.json", "--apply", ","], ["--proposal"], ["--kind", "bootstrap"]],
)
def test_usage_errors_exit_2(h, argv):
    code, doc = h.run(*argv)
    assert (code, doc["outcome"]) == (2, "usage")
    assert not h.file.exists()
