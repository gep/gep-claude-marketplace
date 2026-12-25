"""One name of the project that a note must not hold."""

import re
import unicodedata
from dataclasses import dataclass
from functools import cached_property

from gated_dev.hygiene.scanned_text import ScannedText


@dataclass(frozen=True)
class ScrubEntry:
    """The name `text` of `category`; with `path_only` it counts only next to a `/` or a `\\`.

    A name is found in any case and as a whole word: no letter or digit stands next to it, while `-`, `_`, `.` and a
    backtick end a word. White space in the name stands for any white space, a line break included.
    """

    category: str
    text: str
    path_only: bool = False

    def matches(self, text: str) -> bool:
        return self._pattern.search(self._normalised(text)) is not None

    @cached_property
    def _pattern(self) -> re.Pattern[str]:
        name = r"\s+".join(map(re.escape, self._normalised(self.text).split()))
        word = rf"(?<![^\W_]){name}(?![^\W_])"
        return re.compile(rf"(?<=[/\\]){name}(?![^\W_])|{word}(?=[/\\])" if self.path_only else word)

    def _normalised(self, text: str) -> str:
        visible = "\n".join(line for _, line in ScannedText(text).lines())
        return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", visible).casefold())
