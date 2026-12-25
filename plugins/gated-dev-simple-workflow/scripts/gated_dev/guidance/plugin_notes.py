"""The `## Notes for the plugin` section of a retrospective report: its check and its notes."""

from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.guidance.report_section import ReportSection


class PluginNotes:
    """The problems and the notes of the section `## Notes for the plugin` of the report `text` at `path`.

    The section holds either a form of `NONE` or one or more notes (`PluginNote`), each starting at its `### <slug>` line.
    All notes are judged in one call; their evidence keys must be in `corpus_keys`.

    The check reads form, not meaning:
    - the content of a value is not read: a project name, ticket key, path or quote in it passes, and so does `TBD`;
    - an `Evidence:` line indented under an item is part of that item, so the note then lacks its `Evidence` part;
    - the position of the section, the other sections and two notes with one slug are not judged;
    - an unclosed code fence hides every heading after it, so the section is then missing.
    """

    SECTION = "Notes for the plugin"
    NONE = ("None", "None.", "_None._")

    def __init__(self, path: str, text: str, corpus_keys: frozenset[str]) -> None:
        self.path = path
        self.text = text
        self.corpus_keys = corpus_keys

    def problems(self) -> list[GuidanceProblem]:
        """The problems of the section in file order; those of one note in the order `PluginNote.problems` gives."""
        section = ReportSection(self.text, self.SECTION)
        lines = section.lines()
        if lines is None:
            return [GuidanceProblem(self.path, f"missing section: ## {self.SECTION}")]
        found = [GuidanceProblem(self.path, f"repeated section: ## {self.SECTION}", number) for number in section.repeated()[:1]]
        if not any(line.strip() for _, line, _ in lines):
            reason = f"empty section: ## {self.SECTION} (write None when there are no notes)"
            return [*found, GuidanceProblem(self.path, reason, section.heading())]
        preamble, notes = self._split(lines)
        found.extend(self._preamble_problems(preamble, bool(notes)))
        for note in notes:
            found.extend(GuidanceProblem(self.path, reason, number) for number, reason in note.problems(self.corpus_keys))
        return found

    def notes(self) -> list[PluginNote]:
        """The notes of the section in file order, complete or not; none without the section or for a form of `NONE`."""
        lines = ReportSection(self.text, self.SECTION).lines()
        return [] if lines is None else self._split(lines)[1]

    def _split(self, lines: list[tuple[int, str, bool]]) -> tuple[list[tuple[int, str, bool]], list[PluginNote]]:
        """The lines before the first note, and the notes."""
        preamble: list[tuple[int, str, bool]] = []
        notes: list[PluginNote] = []
        for number, line, fenced in lines:
            if not fenced and (line.startswith("### ") or line.rstrip() == "###"):
                notes.append(PluginNote(number, line[3:].strip(), []))
            elif notes:
                notes[-1].body.append((number, line, fenced))
            else:
                preamble.append((number, line, fenced))
        return preamble, notes

    def _preamble_problems(self, lines: list[tuple[int, str, bool]], has_notes: bool) -> list[GuidanceProblem]:
        """Without notes one `NONE` form is the whole body; every other line before the first note is a problem."""
        found: list[GuidanceProblem] = []
        none_read = False
        stray = False
        for number, line, fenced in lines:
            if not line.strip():
                continue
            if not fenced and line.strip() in self.NONE and (has_notes or not none_read):
                if has_notes:
                    found.append(GuidanceProblem(self.path, "None together with a note", number))
                none_read = True
                stray = False
                continue
            if not stray:
                found.append(GuidanceProblem(self.path, "text outside a note", number))
            stray = True
        return found
