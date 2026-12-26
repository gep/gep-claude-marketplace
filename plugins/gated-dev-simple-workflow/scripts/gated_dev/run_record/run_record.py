"""The reader of run.json: the only way later tools read a run record."""

import copy
import json
import re
from datetime import datetime
from typing import ClassVar

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.run_record.run_record_error import RunRecordError


class RunRecord:
    """A validated run.json. The constructor parses the text and raises RunRecordError; it never returns partial data."""

    VERSION = 2
    VERSIONS = (1, 2)
    KEYS = (
        "version",
        "ticket",
        "title",
        "baseBranch",
        "startedAt",
        "completedAt",
        "mode",
        "modeHistory",
        "planAutoApproved",
        "design",
        "delivery",
        "devTier",
        "tasks",
        "devTierHistory",
        "reviewRounds",
        "findings",
        "decisions",
        "preflight",
        "warnings",
        "prFeedbackRounds",
        "stages",
        "guidance",
        "pluginVersion",
    )
    KEYS_V1 = tuple(key for key in KEYS if key != "stages")
    OPTIONAL_KEYS = ("design", "preflight")
    DESIGN_KEYS = ("ran", "concept", "revisions", "autoApproved")
    DESIGN_DEFAULT: ClassVar[dict] = {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}
    PREFLIGHT_KEYS = ("seeded", "provisional", "reopened")
    PREFLIGHT_DEFAULT: ClassVar[dict] = {"seeded": 0, "provisional": 0, "reopened": 0}
    MODES = ("heavy", "medium", "light")
    DELIVERIES = ("pr", "merge")
    VERDICTS = ("PASS", "CHANGES_REQUIRED")
    COUNT_KEYS = ("critical", "important", "minor")
    STAGE_KEYS = ("stage", "round", "startedAt", "finishedAt", "model", "tier", "tokens")
    STAGES = ("spec", "design", "plan", "dev", "fix-review", "fix-pr", "review")
    DEV_STAGES = ("dev", "fix-review", "fix-pr")
    TIERS = GuidanceRoles.TIERS
    TOKEN_KEYS = ("input", "output")
    GUIDANCE_KEYS: ClassVar[dict[int, tuple[str, ...]]] = {1: ("commit", "files"), 2: ("commit", "files", "applied")}

    def __init__(self, text: str) -> None:
        try:
            data = json.loads(text)
        except ValueError as e:
            raise RunRecordError(f"invalid JSON: {e}") from e
        if not isinstance(data, dict):
            raise RunRecordError("not a JSON object")
        if "version" not in data:
            raise RunRecordError("missing version")
        version = data["version"]
        if type(version) is not int or version not in self.VERSIONS:
            raise RunRecordError(f"unknown version {json.dumps(version)}; this plugin reads versions 1 and 2")
        keys = self.KEYS if version == self.VERSION else self.KEYS_V1
        for key in keys:
            if key not in data and key not in self.OPTIONAL_KEYS:
                raise RunRecordError(f"missing key {key}")
        for key in data:
            if key not in keys:
                raise RunRecordError(f"unknown key {key}")
        self._check(data, version)
        self._data = {key: copy.deepcopy(data[key]) for key in keys if key in data}

    def data(self) -> dict:
        """A deep copy of the record: the keys present, in the order of KEYS (one of OPTIONAL_KEYS is absent in a record without it)."""
        return copy.deepcopy(self._data)

    @property
    def version(self) -> int:
        return self._data["version"]

    @property
    def ticket(self) -> str:
        return self._data["ticket"]

    @property
    def title(self) -> str:
        return self._data["title"]

    @property
    def base_branch(self) -> str:
        return self._data["baseBranch"]

    @property
    def started_at(self) -> str | None:
        return self._data["startedAt"]

    @property
    def completed_at(self) -> str:
        return self._data["completedAt"]

    @property
    def mode(self) -> str:
        return self._data["mode"]

    @property
    def mode_history(self) -> list[dict]:
        return copy.deepcopy(self._data["modeHistory"])

    @property
    def plan_auto_approved(self) -> bool:
        return self._data["planAutoApproved"]

    @property
    def design(self) -> dict:
        """The `design` object, or `DESIGN_DEFAULT` for a record without one."""
        return copy.deepcopy(self._data.get("design", self.DESIGN_DEFAULT))

    @property
    def delivery(self) -> str:
        return self._data["delivery"]

    @property
    def dev_tier(self) -> str | None:
        return self._data["devTier"]

    @property
    def tasks(self) -> list[dict]:
        return copy.deepcopy(self._data["tasks"])

    @property
    def dev_tier_history(self) -> list[dict]:
        return copy.deepcopy(self._data["devTierHistory"])

    @property
    def review_rounds(self) -> int:
        return self._data["reviewRounds"]

    @property
    def findings(self) -> list[dict]:
        return copy.deepcopy(self._data["findings"])

    @property
    def decisions(self) -> dict:
        return copy.deepcopy(self._data["decisions"])

    @property
    def preflight(self) -> dict:
        """The `preflight` counts, or `PREFLIGHT_DEFAULT` for a record without them."""
        return copy.deepcopy(self._data.get("preflight", self.PREFLIGHT_DEFAULT))

    @property
    def warnings(self) -> list[dict]:
        return copy.deepcopy(self._data["warnings"])

    @property
    def pr_feedback_rounds(self) -> int:
        return self._data["prFeedbackRounds"]

    @property
    def stages(self) -> list[dict]:
        """The stage runs; `[]` for a version 1 record."""
        return copy.deepcopy(self._data.get("stages", []))

    @property
    def guidance(self) -> dict:
        """The `guidance` object; a version 1 record reads with `applied: {}`."""
        guidance = copy.deepcopy(self._data["guidance"])
        guidance.setdefault("applied", {})
        return guidance

    @property
    def plugin_version(self) -> str:
        return self._data["pluginVersion"]

    def _check(self, data: dict, version: int) -> None:
        self._string("ticket", data["ticket"])
        self._string("title", data["title"])
        self._string("baseBranch", data["baseBranch"])
        self._string("startedAt", data["startedAt"], nullable=True)
        self._string("completedAt", data["completedAt"])
        self._choice("mode", data["mode"], self.MODES)
        self._string_objects("modeHistory", data["modeHistory"])
        self._boolean("planAutoApproved", data["planAutoApproved"])
        if "design" in data:
            self._design(data["design"])
        self._choice("delivery", data["delivery"], self.DELIVERIES)
        self._string("devTier", data["devTier"], nullable=True)
        self._tasks(data["tasks"])
        self._string_objects("devTierHistory", data["devTierHistory"])
        self._count("reviewRounds", data["reviewRounds"])
        self._findings(data["findings"])
        self._decisions(data["decisions"])
        if "preflight" in data:
            self._preflight(data["preflight"])
        self._string_objects("warnings", data["warnings"])
        self._count("prFeedbackRounds", data["prFeedbackRounds"])
        if "stages" in data:
            self._stages(data["stages"])
        self._guidance(data["guidance"], version)
        self._string("pluginVersion", data["pluginVersion"])

    def _fail(self, path: str, expected: str) -> None:
        raise RunRecordError(f"{path}: expected {expected}")

    def _string(self, path: str, value: object, nullable: bool = False) -> None:
        if value is None and nullable:
            return
        if not isinstance(value, str):
            self._fail(path, "string or null" if nullable else "string")

    def _boolean(self, path: str, value: object) -> None:
        if not isinstance(value, bool):
            self._fail(path, "boolean")

    def _count(self, path: str, value: object) -> None:
        if type(value) is not int or value < 0:
            self._fail(path, "non-negative integer")

    def _choice(self, path: str, value: object, allowed: tuple[str, ...]) -> None:
        if not isinstance(value, str) or value not in allowed:
            self._fail(path, " or ".join(allowed))

    def _list(self, path: str, value: object) -> list:
        if not isinstance(value, list):
            self._fail(path, "list")
        return value

    def _object(self, path: str, value: object, keys: tuple[str, ...] | None = None) -> dict:
        """An object; with `keys` it has exactly these keys."""
        if not isinstance(value, dict):
            self._fail(path, "object")
        if keys is not None:
            for key in keys:
                if key not in value:
                    raise RunRecordError(f"{path}: missing key {key}")
            for key in value:
                if key not in keys:
                    raise RunRecordError(f"{path}: unknown key {key}")
        return value

    def _string_objects(self, path: str, value: object) -> None:
        for i, entry in enumerate(self._list(path, value)):
            for key, item in self._object(f"{path}[{i}]", entry).items():
                self._string(f"{path}[{i}].{key}", item)

    def _tasks(self, value: object) -> None:
        for i, entry in enumerate(self._list("tasks", value)):
            fields = self._object(f"tasks[{i}]", entry, ("task", "tier"))
            self._string(f"tasks[{i}].task", fields["task"])
            self._string(f"tasks[{i}].tier", fields["tier"])

    def _findings(self, value: object) -> None:
        for i, entry in enumerate(self._list("findings", value)):
            path = f"findings[{i}]"
            fields = self._object(path, entry, ("round", *self.COUNT_KEYS, "verdict"))
            for key in ("round", *self.COUNT_KEYS):
                self._count(f"{path}.{key}", fields[key])
            if fields["verdict"] is not None and fields["verdict"] not in self.VERDICTS:
                self._fail(f"{path}.verdict", " or ".join(self.VERDICTS) + " or null")

    def _decisions(self, value: object) -> None:
        fields = self._object("decisions", value, ("count", "byStage"))
        self._count("decisions.count", fields["count"])
        by_stage = self._object("decisions.byStage", fields["byStage"])
        for stage, n in by_stage.items():
            self._count(f"decisions.byStage.{stage}", n)

    def _preflight(self, value: object) -> None:
        fields = self._object("preflight", value, self.PREFLIGHT_KEYS)
        for key in self.PREFLIGHT_KEYS:
            self._count(f"preflight.{key}", fields[key])

    def _design(self, value: object) -> None:
        fields = self._object("design", value, self.DESIGN_KEYS)
        self._boolean("design.ran", fields["ran"])
        self._string("design.concept", fields["concept"], nullable=True)
        self._count("design.revisions", fields["revisions"])
        self._boolean("design.autoApproved", fields["autoApproved"])

    def _guidance(self, value: object, version: int) -> None:
        fields = self._object("guidance", value, self.GUIDANCE_KEYS[version])
        self._string("guidance.commit", fields["commit"], nullable=True)
        for i, name in enumerate(self._list("guidance.files", fields["files"])):
            self._string(f"guidance.files[{i}]", name)
        if "applied" in fields:
            self._applied(fields["applied"])

    def _applied(self, value: object) -> None:
        for role, ids in self._object("guidance.applied", value).items():
            path = f"guidance.applied.{role}"
            if role not in GuidanceRoles.ROLES:
                raise RunRecordError(f"guidance.applied: unknown role {role}")
            if not self._list(path, ids):
                self._fail(path, "non-empty list")
            pattern = re.compile(rf"G-{role}-\d+")
            for i, rule in enumerate(ids):
                if not isinstance(rule, str) or not pattern.fullmatch(rule):
                    self._fail(f"{path}[{i}]", f"G-{role}-<n>")

    def _stages(self, value: object) -> None:
        previous: datetime | None = None
        for i, entry in enumerate(self._list("stages", value)):
            path = f"stages[{i}]"
            fields = self._object(path, entry, self.STAGE_KEYS)
            self._choice(f"{path}.stage", fields["stage"], self.STAGES)
            if type(fields["round"]) is not int or fields["round"] < 1:
                self._fail(f"{path}.round", "positive integer")
            started = self._time(f"{path}.startedAt", fields["startedAt"])
            finished = self._time(f"{path}.finishedAt", fields["finishedAt"])
            if started > finished:
                raise RunRecordError(f"{path}: startedAt is after finishedAt")
            if previous is not None and started < previous:
                raise RunRecordError(f"{path}: not ordered by startedAt")
            previous = started
            self._string(f"{path}.model", fields["model"], nullable=True)
            self._tier(path, fields)
            self._tokens(f"{path}.tokens", fields["tokens"])

    def _time(self, path: str, value: object) -> datetime:
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value)
            except ValueError:
                parsed = None
            if parsed is not None and parsed.tzinfo is not None:
                return parsed
        self._fail(path, "ISO-8601 time with a time zone")
        raise AssertionError  # unreachable: _fail raises

    def _tier(self, path: str, fields: dict) -> None:
        tier = fields["tier"]
        if tier is None:
            return
        if not isinstance(tier, str) or tier not in self.TIERS:
            self._fail(f"{path}.tier", " or ".join(self.TIERS) + " or null")
        if fields["stage"] not in self.DEV_STAGES:
            raise RunRecordError(f"{path}.tier: only a dev stage has a tier")

    def _tokens(self, path: str, value: object) -> None:
        if value is None:
            return
        fields = self._object(path, value, self.TOKEN_KEYS)
        for key in self.TOKEN_KEYS:
            self._count(f"{path}.{key}", fields[key])
