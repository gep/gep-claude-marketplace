"""The requirements pass of one flow: which tickets to read, which results to accept, what is left to ask."""

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.flow.flow_state import FlowState
from gated_dev.flow_error import FlowError
from gated_dev.launch.check_name import CheckName
from gated_dev.launch.preflight_config import PreflightConfig
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError
from gated_dev.requirements.dependency_graph import DependencyGraph
from gated_dev.requirements.requirements_answers import RequirementsAnswers
from gated_dev.requirements.requirements_item import RequirementsItem
from gated_dev.requirements.requirements_result import RequirementsResult
from gated_dev.requirements.requirements_scope import RequirementsScope
from gated_dev.requirements.requirements_store import RequirementsStore
from gated_dev.requirements.requirements_ticket import RequirementsTicket


class RequirementsPass:
    """The pass of the flow `state`, which the caller has loaded and, for anything but a dry run, locked.

    It starts no agent and asks nothing: the driver session does, between `list`, `collect` and `answer`. The flow state is
    written before the files of the pass, so that after a crash a ticket is read, or an item asked, once more; only files the
    scope check reports are deleted before that. The fingerprint of the scope check is written last, because it covers both.
    """

    NOTHING: ClassVar[dict[str, Any]] = {
        "baseCommit": None, "read": [], "batches": [], "cached": [], "failed": [], "settled": [], "open": [], "warnings": [],
    }  # fmt: skip
    """The answer of `list` when the pass is off."""
    FAILED: ClassVar[dict[str, str]] = {
        "needs-decision": "the agent stopped with NEEDS_DECISION",
        "no-result": "the agent ended without a result line",
        "denied": "the agent was denied",
    }
    FAILED_FORM = re.compile(rf"(?P<key>\S+) (?P<why>{'|'.join(FAILED)})")
    GROUPS = ("needs", "humanWork", "dependsOn", "questions")

    def __init__(self, project: TicketProject, config: Mapping[str, Any], state: FlowState) -> None:
        self.project = project
        self.config = config
        self.state = state
        self.settings = config["flow"]["preflight"]
        self.check_names = [check["name"] for check in self.settings["checks"]]
        self.store = RequirementsStore(state.directory)
        self.scope = RequirementsScope(project.root, state.directory.parents[1], project.run, state.path)

    # --- the listing ------------------------------------------------------------

    def list(self, tickets: Sequence[RequirementsTicket], *, refresh: bool, before_launch: bool, dry_run: bool) -> dict:
        """Which of `tickets` (every ticket of the flow, in pick order) have to be read, and what is open for the others.

        `refresh` reads every eligible ticket. `before_launch` leaves out a ticket whose reading failed with this text, and the
        open items of a ticket the listing before had as eligible: they were asked then. A dry run writes and deletes nothing.
        """
        before = self._listed()
        failed = self.state.requirements.get("failed", {}) if before_launch else {}
        listed = {t.key: {"title": t.title, "blockedBy": t.blocked_by, "hash": t.hash, "eligible": t.eligible, "done": t.done} for t in tickets}
        commit, warnings = self._base()
        read, cached, known, settled, opened = [], [], [], [], []
        for key, entry in listed.items():
            if not entry["eligible"]:
                continue
            result = None if refresh else self.store.current(key, entry["hash"])
            if result is not None:
                cached.append(key)
                items = self._open(key, result, listed)
                if not items["humanWork"] and not items["dependsOn"]:
                    settled.append(key)
                if not (before_launch and before.get(key, {}).get("eligible")):
                    opened.append(items)
            elif not refresh and failed.get(key, {}).get("hash") == entry["hash"]:
                known.append(key)
            else:
                read.append(key)
        if not dry_run:
            self.state.requirements = {"at": self._now(), "tickets": listed, "failed": {key: failed[key] for key in known}}
            self.state.save()
            self._prepare(tickets, read, stale=(before.keys() | listed.keys()) - set(read), commit=commit)
        size = self.settings["parallel"]
        return {
            "baseCommit": commit,
            "read": [
                {
                    "key": key,
                    "title": listed[key]["title"],
                    "input": None if dry_run else str(self.store.input_path(key)),
                    "result": None if dry_run else str(self.store.result_path(key)),
                }
                for key in read
            ],
            "batches": [read[i : i + size] for i in range(0, len(read), size)],
            "cached": cached,
            "failed": known,
            "settled": settled,
            "open": self._with_items(opened),
            "warnings": warnings,
        }

    def _prepare(self, tickets: Sequence[RequirementsTicket], read: Sequence[str], *, stale: set[str], commit: str) -> None:
        """The input files of the tickets in `read`. Their old results go first, so a result found later is new."""
        self.store.remove_all([*map(self.store.result_path, read), *map(self.store.input_path, stale)])
        for ticket in tickets:
            if ticket.key in read:
                self.store.write(
                    self.store.input_path(ticket.key),
                    {
                        "key": ticket.key,
                        "title": ticket.title,
                        "text": ticket.text,
                        "ticketHash": ticket.hash,
                        "baseCommit": commit,
                        "blockedBy": ticket.blocked_by,
                        "others": [{"key": other.key, "title": other.title} for other in tickets if other.key != ticket.key and not other.done],
                        "checks": self.check_names,
                    },
                )
        self._take_fingerprint()

    def _base(self) -> tuple[str, list[str]]:
        """HEAD of the main checkout, the code the agents read, and a warning when it is not `origin/<base>` as last fetched."""
        root = str(self.project.root)
        head = str(self.project.run("git", ["-C", root, "rev-parse", "HEAD"]).stdout).strip()
        base = BaseBranch(root, self.project.run, self.project.resolve_base(ticket={}, config=self.config))
        try:
            remote = base.head()
        except MaintError:
            return head, []
        if remote == head:
            return head, []
        return head, [f"the agents read the main checkout, which is at {head[:12]} and not at {base.ref} ({remote[:12]}) as last fetched"]

    # --- after a batch ------------------------------------------------------------

    def collect(self, keys: Sequence[str], failed: Sequence[str]) -> dict:
        """Accepts or refuses what the agents of one batch left: `keys` ended with a result, `failed` holds `KEY <why>`.

        A path the scope check reports refuses every ticket of the call, because the agents ran at the same time. Such paths
        stay as they are, except for the files of the pass: nobody checked what is in them now, and the new fingerprint would
        make them the baseline, so they are deleted. A ticket whose result is gone is read again, one whose answers are gone is
        asked again, and one of a later batch whose input is gone is refused with this call: its agent must not start.

        The agents can write to what this method reads, so the changed files go before the listing is used, and a scope check
        that fails raises what `discard` returns. Any other error about the call itself changes nothing.
        """
        reasons = [self._failure(value) for value in failed]
        call = [*keys, *(key for key, _ in reasons)]
        listed = self._listed()
        for key in call:
            if call.count(key) > 1:
                raise FlowError(f"{key} is given twice")
        absent = [key for key in call if key not in listed or not self.store.input_path(key).exists()]
        not_waiting = FlowError(f"{absent[0]} is not waiting for a result; run flow.py requirements first") if absent else None
        if not_waiting and not self._fingerprint_path().exists():  # no pass is open
            raise not_waiting
        try:
            changed = self.scope.changed(self.store.read_or_none(self._fingerprint_path()), [self.store.result_path(key) for key in call])
        except FlowError as error:
            raise self.discard(error) from error
        paths = [Path(self.project.root) / path for path in changed]
        if not_waiting and self.state.path not in paths:
            raise not_waiting
        self.store.remove_all(entry for entry in map(self.store.entry, paths) if entry)
        if not_waiting:
            raise FlowError(f"{not_waiting}; files changed while the agents ran, the flow state too: {', '.join(changed)}")
        given = dict(reasons)
        accepted: dict[str, tuple[dict, Mapping]] = {}
        refused, messages = [], []
        for key in call:
            try:
                if key in given:
                    raise FlowError(given[key])
                if changed:
                    raise FlowError("files outside the results of this batch changed while its agents ran")
                source = self.store.read(self.store.input_path(key))
                result, dropped = self._result(key, source, listed)
            except FlowError as error:
                refused.append({"key": key, "reason": str(error)})
            else:
                accepted[key] = (result, source)
                messages += [{"key": key, "message": message} for message in dropped]
        for key, entry in listed.items():
            if key not in call and entry["eligible"] and self.store.input_path(key) in paths:
                refused.append({"key": key, "reason": "its input file changed while the agents of another batch ran"})
        self._record(accepted, refused, listed)
        self._store(accepted, refused)
        return {
            "accepted": list(accepted),
            "refused": refused,
            "scope": changed,
            "messages": messages,
            "open": self._with_items([self._open(key, result, listed) for key, (result, _) in accepted.items()]),
        }

    def discard(self, error: Exception) -> FlowError:
        """Deletes every file of the pass, because `error` leaves open what the agents changed. Returns the error to raise."""
        message = f"{error}. So nothing tells what the agents changed: check the main checkout and the config and hooks of its git dir"
        try:
            self.store.clear()
        except FlowError as left:
            return FlowError(f"{message}. Not every stored result and answer could be deleted: {left}")
        return FlowError(f"{message}. Every stored result and answer was deleted")

    def _failure(self, value: str) -> tuple[str, str]:
        found = self.FAILED_FORM.fullmatch(value)
        if not found:
            raise FlowError(f"--failed must be 'KEY <{'|'.join(self.FAILED)}>', got {value!r}")
        return found["key"], self.FAILED[found["why"]]

    def _result(self, key: str, source: Mapping[str, Any], listed: Mapping[str, dict]) -> tuple[dict, list[str]]:
        raw = self.store.read(self.store.result_path(key))
        if raw is None:
            raise FlowError("the agent wrote no result file")
        result, messages = RequirementsResult(raw).trimmed(source, listed)
        return {**result, "provisional": result["provisional"] or self._is_waiting(key, listed)}, messages

    def _record(self, accepted: Mapping[str, tuple[dict, Mapping]], refused: Sequence[Mapping[str, str]], listed: Mapping[str, dict]) -> None:
        failed = self.state.requirements.setdefault("failed", {})
        for entry in refused:
            failed[entry["key"]] = {"hash": listed[entry["key"]]["hash"], "reason": entry["reason"], "at": self._now()}
        for key, (result, _) in accepted.items():
            failed.pop(key, None)
            if not result["humanWork"]:  # the question that put it last is gone, and with it the way to take that back
                self.state.run_last.pop(key, None)
        self.state.save()

    def _store(self, accepted: Mapping[str, tuple[dict, Mapping]], refused: Sequence[Mapping[str, str]]) -> None:
        """The input files go last: while one is there, a refused result that could not be deleted does not count."""
        self.store.remove_all(self.store.result_path(entry["key"]) for entry in refused)
        self.store.remove_all(self.store.input_path(entry["key"]) for entry in refused)
        for key, (result, source) in accepted.items():
            self.store.accept(key, result, at=self._now(), checks=source["checks"])
        self._take_fingerprint()

    # --- the answers ----------------------------------------------------------------

    def answer(self, key: str, texts: Sequence[str]) -> dict:
        """Records the answers `texts` (`RequirementsItem`) about `key` and their effects; one that is invalid records none."""
        listed = self._listed()
        result = self.result(key)
        if result is None:
            raise FlowError(f"{key} has no current result; run flow.py requirements first")
        items = [RequirementsItem(text) for text in texts]
        names = [(item.group, item.key, item.id) for item in items]
        if len(set(names)) < len(names):
            raise FlowError("two --item values answer the same thing")
        earlier = self.state.dependencies.get(key, {})
        words = [item.answer(result, earlier) for item in items]
        answers = RequirementsAnswers(self.store, key, listed[key]["hash"])
        at = self._now()
        for item, word in zip(items, words, strict=True):
            if item.group == "needs":
                answers.see_needs(self._uncovered(result), at=at)
            elif item.group == "humanWork":
                works = [work["what"] for work in result["humanWork"]]
                self._apply_human_work(key, word, works, at)
                answers.answer_human_work(self.state.parent, word, works, at=at)
            elif item.group == "dependsOn":
                self._apply_dependency(key, str(item.key), word, result, at)
                answers.answer_dependency(self.state.parent, str(item.key), word, at=at)
            else:
                question = item.question(result)
                provisional = result["provisional"] or self._is_waiting(key, listed)
                answers.answer_question(question["id"], question["question"], word, at=at, provisional=provisional)
        self.state.save()
        answers.save()
        return {
            "key": key,
            "recorded": [{"item": item.text, "answer": word} for item, word in zip(items, words, strict=True)],
            "open": self._with_items([self._open(key, result, listed)]),
        }

    def _apply_human_work(self, key: str, word: str, works: Sequence[str], at: str) -> None:
        status = self.state.tickets.get(key, {}).get("status")
        if status is not None and not (word == "skip" and status == "skipped"):
            raise FlowError(f"{key} is already in the flow of {self.state.parent} ({status}); flow.py retry frees a skipped one")
        if word == "skip":
            self.state.skip(key, f"human work: {'; '.join(works)}")
        elif word == "last":
            self.state.run_last[key] = at
        else:
            self.state.run_last.pop(key, None)

    def _apply_dependency(self, key: str, other: str, word: str, result: Mapping[str, Any], at: str) -> None:
        edges = self.state.dependencies.setdefault(key, {})
        if word == "accept":
            cycle = self._graph().cycle(key, other)
            if cycle:
                raise FlowError(f"{key} cannot wait for {other}: that closes the cycle {' -> '.join(cycle)}")
            edges[other] = {"at": at, "reason": next(entry["reason"] for entry in result["dependsOn"] if entry["key"] == other)}
        else:
            edges.pop(other, None)
        if not edges:
            del self.state.dependencies[key]

    def _graph(self) -> DependencyGraph:
        """The unfinished declared and the accepted dependencies; a done ticket waits for nothing."""
        listed, accepted = self._listed(), self.state.dependencies
        waiting = [key for key in listed.keys() | accepted.keys() if not listed.get(key, {}).get("done")]
        return DependencyGraph({key: [*listed.get(key, {}).get("blockedBy", []), *accepted.get(key, {})] for key in waiting})

    # --- shared -----------------------------------------------------------------------

    def result(self, key: str) -> dict | None:
        """The accepted result of `key` for its text in the last listing, or None."""
        entry = self._listed().get(key)
        return self.store.current(key, entry["hash"]) if entry else None

    def _open(self, key: str, result: Mapping[str, Any], listed: Mapping[str, dict]) -> dict:
        """What `result` asks and nobody answered.

        An answer with an effect counts only while the effect is in the flow state: a skipped ticket that `retry` freed is
        asked about again.
        """
        answers = RequirementsAnswers(self.store, key, listed[key]["hash"])
        work = answers.human_work_answer(self.state.parent, [entry["what"] for entry in result["humanWork"]])
        skipped = self.state.tickets.get(key, {}).get("status") == "skipped"
        settled = {None: False, "run": True, "skip": skipped, "last": key in self.state.run_last}.get(work, False)
        accepted, blockers = self.state.dependencies.get(key, {}), listed[key]["blockedBy"]
        return {
            "key": key,
            "title": listed[key]["title"],
            "provisional": result["provisional"],
            "needs": [need for need in self._uncovered(result) if not answers.has_seen(need)],
            "humanWork": [] if settled else result["humanWork"],
            "dependsOn": [
                entry
                for entry in result["dependsOn"]
                if entry["key"] not in accepted
                and entry["key"] not in blockers
                and not listed.get(entry["key"], {"done": True})["done"]
                and answers.dependency_answer(self.state.parent, entry["key"]) != "ignore"
            ],
            "questions": [question for question in result["questions"] if answers.question_answer(question["question"]) is None],
        }

    def _is_waiting(self, key: str, listed: Mapping[str, dict]) -> bool:
        """`key` depends on a ticket that is not done: a blocker of the listing, or an accepted dependency of this flow."""
        if listed[key]["blockedBy"]:  # holds only unfinished blockers
            return True
        return any(not listed.get(other, {}).get("done") for other in self.state.dependencies.get(key, {}))

    def _with_items(self, entries: Sequence[dict]) -> list[dict]:
        return [entry for entry in entries if any(entry[group] for group in self.GROUPS)]

    def _uncovered(self, result: Mapping[str, Any]) -> list[str]:
        """The needs that name no declared or built-in check."""
        covered = {CheckName(name).folded for name in (*PreflightConfig.BUILT_IN, *self.check_names)}
        return [need for need in result["needs"] if CheckName(need).folded not in covered]

    def _listed(self) -> dict[str, dict]:
        """The tickets of the last listing."""
        return self.state.requirements.get("tickets", {})

    def _fingerprint_path(self) -> Path:
        return self.store.scope_path(self.state.file_stem)

    def _take_fingerprint(self) -> None:
        self.store.write(self._fingerprint_path(), self.scope.snapshot())

    def _now(self) -> str:
        return self.state.iso(self.state.now())
