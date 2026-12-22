"""docs/scaffolding-review.md: the author's questions about the cross-install numbers name fields that are really sent."""

import re

import pytest

from gated_dev.telemetry.maint_event import MaintEvent
from gated_dev.telemetry.run_event import RunEvent
from gd_testkit import GD

DOCUMENT = GD.parents[1] / "docs" / "scaffolding-review.md"
HEADINGS = ("## When", "## Where the numbers come from", "## Questions", "## Rule")
COLUMNS = ["Question", "Numbers", "Points to removal when"]
FIELDS = (*RunEvent.FIELDS, *MaintEvent.FIELDS)
CODE = re.compile(r"`([^`]*)`")


def _text() -> str:
    return DOCUMENT.read_text(encoding="utf-8")


def _section(heading: str) -> str:
    match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _rows() -> list[list[str]]:
    """The cells of each line of the questions table, its header first and without the separator."""
    lines = [line for line in _section("## Questions").splitlines() if line.startswith("|")]
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return [rows[0], *rows[2:]]


def test_the_headings_are_there_in_order():
    assert tuple(re.findall(r"^## .+$", _text(), re.MULTILINE)) == HEADINGS


def test_the_questions_table_has_its_columns_and_the_five_questions():
    header, *rows = _rows()
    assert header == COLUMNS
    assert all(len(row) == len(COLUMNS) and all(row) for row in rows)
    questions = " ".join(row[0] for row in rows)
    for needle in ("spec stage", "three tiers", "review find", "light ever raised", "stop points"):
        assert needle in questions, needle


def test_every_name_in_the_numbers_column_is_sent():
    names = [name for row in _rows()[1:] for name in CODE.findall(row[1])]
    assert names
    for name in names:
        if name.endswith(".*"):
            assert any(field.startswith(name[:-1]) for field in FIELDS), name
        else:
            assert name in FIELDS, name


@pytest.mark.parametrize(
    "needle",
    (
        "only with numbers",
        "maint.py audit",
        "README.md#telemetry",
        "`decisions.md`",
    ),
)
def test_the_document_says(needle):
    assert needle in _text(), needle
