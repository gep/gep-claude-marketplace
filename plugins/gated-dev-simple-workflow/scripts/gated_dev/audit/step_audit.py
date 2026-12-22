"""What the newest uses of one step add up to."""

from collections.abc import Callable

from gated_dev.audit.step_use import StepUse


class StepAudit:
    """The uses of one step, newest ticket first, cut to the window: uses are taken until their known runs reach `window`.

    Missing data never counts as zero: a use without stage runs or an unknown number keeps the step from `no-effect`.
    """

    WINDOW = 10
    CONTEXT = ("rounds",)
    """Numbers that are printed and never count as a change."""
    UNKNOWN = "unknown"

    def __init__(self, uses: list[StepUse], window: int) -> None:
        self.window = window
        self.uses: list[StepUse] = []
        self.runs = 0
        for use in uses:
            self.uses.append(use)
            self.runs += use.runs or 0
            if self.runs >= window:
                break

    @property
    def result(self) -> str:
        """`not measured`, `changed`, `unknown`, `too few runs` or `no-effect`: the first that applies."""
        if self.uses[0].changes is None:
            return "not measured"
        changes = [value for use in self.uses for name, value in use.changes.items() if name not in self.CONTEXT]
        if any(value is not None and value > 0 for value in changes):
            return "changed"
        if None in changes or not all(use.complete for use in self.uses):
            return self.UNKNOWN
        if self.runs < self.window:
            return "too few runs"
        return "no-effect"

    @property
    def cells(self) -> list[str]:
        """The cells `Runs`, `Time`, `Tokens in / out` and `Changed` of the step's row."""
        tokens = [item for use in self.uses for item in (use.tokens if use.tokens is not None else [None])]
        return [
            self._cell([use.runs for use in self.uses], lambda runs: str(sum(runs))),
            self._cell([use.seconds for use in self.uses], self._time),
            self._cell(tokens, self._tokens),
            self._changed(),
        ]

    def _cell(self, parts: list, render: Callable[[list], str]) -> str:
        """The known parts rendered; `+ unknown` when some are missing, `unknown` when nothing is known."""
        known = [part for part in parts if part is not None]
        if len(known) == len(parts):
            return render(known)
        return f"{render(known)} + {self.UNKNOWN}" if known else self.UNKNOWN

    def _time(self, seconds: list[int]) -> str:
        total = sum(seconds)
        return f"{total // 3600}h {total % 3600 // 60:02d}m"

    def _tokens(self, tokens: list[dict]) -> str:
        return f"{sum(item['input'] for item in tokens)} / {sum(item['output'] for item in tokens)}"

    def _changed(self) -> str:
        names = self.uses[0].changes
        if names is None:
            return "-"
        cells = []
        for name in names:
            cell = self._cell([use.changes[name] for use in self.uses], lambda values: str(sum(values)))
            cells.append(f"{name} {cell}")
        return ", ".join(cells)
