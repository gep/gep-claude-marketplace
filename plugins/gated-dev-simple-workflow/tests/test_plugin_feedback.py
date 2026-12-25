"""This repository's side of plugin feedback: the issue form, the pull request template and the triage rule.

The form is read line by line (no YAML library), as `test_scheduling_example.py` reads a workflow.
"""

import re

import pytest

from gd_testkit import GD

REPO = GD.parents[1]
FORM = REPO / ".github" / "ISSUE_TEMPLATE" / "plugin-feedback.yml"
PR_TEMPLATE = REPO / ".github" / "pull_request_template.md"
CLAUDE_MD = REPO / "CLAUDE.md"
README = GD / "README.md"
TRIAGE_SECTIONS = [(CLAUDE_MD, "Feedback issues (binding)"), (README, "Feedback about this plugin")]

# PF-6 builds an issue body and compares it with these fields: (id, type, label), in the order of the form.
FIELDS = [
    ("area", "dropdown", "Area"),
    ("pattern-slug", "input", "Pattern slug"),
    ("plugin-version", "input", "Plugin version"),
    ("what-happened", "textarea", "What happened"),
    ("numbers", "textarea", "Numbers"),
    ("suggested-change", "textarea", "Suggested change"),
    ("why-not-guidance", "textarea", "Why guidance or config cannot solve it"),
]
AREAS = ["spec", "design", "plan", "dev", "review", "orchestrator", "flow", "maint", "config", "docs"]


class IssueForm:
    """A GitHub issue form as text: its top-level keys and the elements of `body`."""

    def __init__(self, text: str):
        self.text = text

    def top(self) -> dict[str, str]:
        return dict(re.findall(r"^(\w+):[ \t]*(.*)$", self.text, re.MULTILINE))

    def elements(self) -> list[str]:
        """The text of each `body` element; each starts with `type:`."""
        body = self.text.partition("\nbody:\n")[2]
        return [part for part in re.split(r"^  - ", body, flags=re.MULTILINE) if part.strip()]

    def fields(self) -> list[str]:
        """The elements the reporter fills in."""
        return [element for element in self.elements() if not element.startswith("type: markdown")]

    def value(self, element: str, key: str) -> str | None:
        match = re.search(rf"^ *{key}: (.+)$", element, re.MULTILINE)
        return match.group(1) if match else None

    def required(self, element: str) -> bool:
        return re.search(r"^    validations:\n      required: true$", element, re.MULTILINE) is not None

    def options(self, element: str) -> list[str]:
        block = re.search(r"^      options:\n((?:        - .+\n)+)", element, re.MULTILINE)
        return [line.strip().removeprefix("- ") for line in block.group(1).splitlines()] if block else []


@pytest.fixture(name="form")
def form_fixture() -> IssueForm:
    return IssueForm(FORM.read_text(encoding="utf-8"))


def test_the_form_has_its_top_level_values_and_only_documented_keys(form):
    top = form.top()
    assert set(top) == {"name", "description", "title", "labels", "body"}
    assert top["name"] == "Workflow plugin feedback"
    assert top["description"]
    assert top["title"] == '"[plugin-feedback] <area>: <pattern>"'
    # `accepted` is added by a maintainer after triage, so the form must not apply it.
    assert top["labels"] == '["plugin-feedback"]'


def test_the_body_starts_with_the_public_text_warning(form):
    first = form.elements()[0]
    assert first.startswith("type: markdown")
    assert form.value(first, "id") is None
    text = " ".join(first.split())
    assert "This issue is public" in text
    assert "Name no project, ticket key, path or person" in text
    assert "quote nothing from a ticket, a commit or a review" in text
    assert "Replace `<area>` and `<pattern>` in the title" in text
    assert "open issue with the same pattern slug" in text


def test_the_fields_are_these_in_this_order(form):
    found = [(form.value(e, "id"), form.value(e, "type"), form.value(e, "label")) for e in form.fields()]
    assert found == FIELDS


def test_every_field_has_a_description_and_is_required(form):
    for element in form.fields():
        assert form.value(element, "description"), element
        assert form.required(element), element


def test_ids_and_labels_are_unique_and_ids_hold_only_allowed_characters(form):
    ids = [form.value(e, "id") for e in form.fields()]
    labels = [form.value(e, "label") for e in form.fields()]
    assert len(set(ids)) == len(ids)
    assert len(set(labels)) == len(labels)
    assert all(re.fullmatch(r"[A-Za-z0-9_-]+", i) for i in ids)


def test_the_area_options_are_the_ten_areas(form):
    area = form.fields()[0]
    assert form.options(area) == AREAS


def test_the_placeholders_name_no_real_version(form):
    fields = {form.value(e, "id"): e for e in form.fields()}
    assert form.value(fields["pattern-slug"], "placeholder") == "plan/repeated-question"
    assert form.value(fields["plugin-version"], "placeholder") == "X.Y.Z"


def test_the_pull_request_template_asks_the_three_questions_for_a_plugin_change():
    text = PR_TEMPLATE.read_text(encoding="utf-8")
    assert "## For a change to a plugin" in text
    assert "Delete this section when nothing under `plugins/` changes" in text
    assert re.findall(r"^### \d\. (.+)$", text.partition("## For a change to a plugin")[2], re.MULTILINE) == [
        "Why is this not project guidance or config?",
        "What is the evidence: which feedback issues, and how many projects?",
        "Do the public repo hygiene rules of `CLAUDE.md` hold, and does `uv run pytest` pass?",
    ]


def _section(path, heading: str) -> str:
    """The text of a `##` section, whitespace collapsed."""
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, heading
    return " ".join(match.group(1).split())


@pytest.mark.parametrize(("path", "heading"), TRIAGE_SECTIONS, ids=["claude-md", "readme"])
@pytest.mark.parametrize(
    "rule",
    [
        "`plugin-feedback`",
        "becomes work only when a maintainer adds the label `accepted`",
        "`/ticket GH-<n>` started by hand has no such check",
        "the same slug are comments on one issue, and their number is the evidence",
        "the maintainer writes the ticket in their own words",
        "rewriting title and body before adding `accepted`",
        "as a new issue when the author is not an owner, member or collaborator or when the comments carry reported text",
    ],
)
def test_the_triage_rule_is_stated(path, heading, rule):
    assert rule in _section(path, heading)


def test_claude_md_stays_within_the_line_limit():
    assert len(CLAUDE_MD.read_text(encoding="utf-8").splitlines()) <= 200
