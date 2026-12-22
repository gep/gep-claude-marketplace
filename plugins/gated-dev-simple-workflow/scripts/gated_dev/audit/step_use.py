"""What one ticket says about one step."""


class StepUse:
    """One step (`group` `stage`, `mode` or `tier`, and its `name`) in one ticket.

    `runs` and `seconds` are None when the record does not say. `tokens` holds one `{input, output}` or None per stage run
    counted here, and is None when the runs themselves are unknown. `changes` is None for a step without a measure; a None
    value is a number that is unknown. `complete` is False when the record has no stage runs.
    """

    def __init__(
        self,
        group: str,
        name: str,
        *,
        runs: int | None,
        seconds: int | None,
        tokens: tuple[dict | None, ...] | None,
        changes: dict[str, int | None] | None,
        complete: bool,
    ) -> None:
        self.group = group
        self.name = name
        self.runs = runs
        self.seconds = seconds
        self.tokens = tokens
        self.changes = changes
        self.complete = complete
