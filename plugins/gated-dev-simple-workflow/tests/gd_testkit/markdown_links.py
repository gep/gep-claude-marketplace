"""The relative links and heading anchors of a Markdown file, checked the way GitHub resolves them."""

import re
from pathlib import Path


class MarkdownLinks:
    """The links of one Markdown file; fenced blocks, inline code and URLs with a scheme are not links."""

    FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
    HEADING = re.compile(r"#{1,6}\s+(.+?)\s*$")
    CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
    LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
    SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")

    def __init__(self, path: Path):
        self.path = path

    def broken(self) -> list[str]:
        """The relative links whose target file or heading anchor does not exist, in the order of the file."""
        return [target for target in self.targets() if not self._resolves(target)]

    def targets(self) -> list[str]:
        """The targets of the relative links, anchors included."""
        paragraphs = re.split(r"\n[ \t]*\n", self._unfenced())
        found = [target for paragraph in paragraphs for target in self.LINK.findall(self.CODE.sub("", paragraph))]
        return [target for target in found if not self.SCHEME.match(target)]

    def anchors(self) -> set[str]:
        """The anchors of the headings; a repeated heading gets `-1`, `-2`, ..."""
        found: set[str] = set()
        for line in self._unfenced().splitlines():
            heading = self.HEADING.match(line)
            if not heading:
                continue
            slug = self._slug(heading.group(1))
            anchor, repeat = slug, 0
            while anchor in found:
                repeat += 1
                anchor = f"{slug}-{repeat}"
            found.add(anchor)
        return found

    def _resolves(self, target: str) -> bool:
        name, _, anchor = target.partition("#")
        file = self.path.parent / name if name else self.path
        if not file.exists():
            return False
        return not anchor or file.suffix != ".md" or anchor in MarkdownLinks(file).anchors()

    def _unfenced(self) -> str:
        """The text with the lines of fenced code blocks left empty."""
        kept, fence = [], ""
        for line in self.path.read_text(encoding="utf-8").splitlines():
            mark = self.FENCE.match(line)
            if fence:
                if mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
                    fence = ""
                kept.append("")
            elif mark and not (mark.group(1).startswith("`") and "`" in mark.group(2)):
                fence = mark.group(1)
                kept.append("")
            else:
                kept.append(line)
        return "\n".join(kept)

    def _slug(self, heading: str) -> str:
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
