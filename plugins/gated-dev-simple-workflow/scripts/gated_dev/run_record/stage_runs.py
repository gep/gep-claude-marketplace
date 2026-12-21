"""The stage runs of the run record, from the `stageRuns` list of state.json."""

from datetime import UTC, datetime

from gated_dev.run_record.run_record import RunRecord


class StageRuns:
    """The entries the orchestrator wrote to `state.stageRuns`, cleaned into the `stages` of a run record.

    Nothing is computed or estimated: an unusable entry is dropped, an unusable `model`, `tier` or `tokens` becomes null,
    and the `round` of an entry is its place among the runs of the same stage in start order (a `round` in the state is ignored).
    """

    TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

    def __init__(self, entries: object) -> None:
        self.entries = entries

    def stages(self) -> list[dict]:
        """The entries in start order, each with the keys of `RunRecord.STAGE_KEYS`; `[]` when `entries` is not a list."""
        if not isinstance(self.entries, list):
            return []
        runs = []
        for entry in self.entries:
            run = self._run(entry)
            if run is not None:
                runs.append(run)
        runs.sort(key=lambda run: run["startedAt"])  # stable: equal start times keep the order of the state
        seen: dict[str, int] = {}
        result = []
        for run in runs:
            seen[run["stage"]] = seen.get(run["stage"], 0) + 1
            result.append(
                {
                    "stage": run["stage"],
                    "round": seen[run["stage"]],
                    "startedAt": run["startedAt"].strftime(self.TIME_FORMAT),
                    "finishedAt": run["finishedAt"].strftime(self.TIME_FORMAT),
                    "model": self._model(run["model"]),
                    "tier": self._tier(run["stage"], run["tier"]),
                    "tokens": self._tokens(run["tokens"]),
                }
            )
        return result

    def _run(self, entry: object) -> dict | None:
        """The entry with its times parsed (UTC, whole seconds), or None when it must be dropped."""
        if not isinstance(entry, dict) or entry.get("stage") not in RunRecord.STAGES:
            return None
        started = self._time(entry.get("startedAt"))
        finished = self._time(entry.get("finishedAt"))
        if started is None or finished is None or finished < started:
            return None
        return {
            "stage": entry["stage"],
            "startedAt": started,
            "finishedAt": finished,
            "model": entry.get("model"),
            "tier": entry.get("tier"),
            "tokens": entry.get("tokens"),
        }

    def _time(self, value: object) -> datetime | None:
        if not isinstance(value, str):
            return None
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(UTC).replace(microsecond=0)

    def _model(self, value: object) -> str | None:
        return value if isinstance(value, str) and value else None

    def _tier(self, stage: str, value: object) -> str | None:
        if stage in RunRecord.DEV_STAGES and isinstance(value, str) and value in RunRecord.TIERS:
            return value
        return None

    def _tokens(self, value: object) -> dict | None:
        """`{input, output}` when both are non-negative integers, otherwise None; extra keys are dropped."""
        if not isinstance(value, dict):
            return None
        counts = {}
        for key in RunRecord.TOKEN_KEYS:
            count = value.get(key)
            if type(count) is not int or count < 0:
                return None
            counts[key] = count
        return counts
