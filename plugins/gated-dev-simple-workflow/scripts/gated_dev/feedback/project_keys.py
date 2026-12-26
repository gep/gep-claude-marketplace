"""The ticket keys of a project in a text."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.scrub_entry import ScrubEntry
from gated_dev.hygiene.scanned_text import ScannedText


class ProjectKeys:
    """Finds ticket keys: the known ones, others with a prefix of a known one, `#<number>`, and what `keyPattern` accepts.

    Known are the names of the ticket directories in the checkouts `root` and `top`. `keyPattern` is applied only when it
    tells a key from a word: the default pattern accepts any word. `look_alikes` are never keys. Raises `FeedbackError`
    when a ticket directory cannot be read.
    """

    CATEGORY = "ticket-key"
    PLAIN_WORD = "workflow"
    NUMBERED = re.compile(r"(.+)-\d+")
    GITHUB = re.compile(r"#\d+(?![^\W_])")
    RUN = re.compile(r"[\w.-]+")
    WORD = re.compile(r"[^\W_]+")

    def __init__(self, root: str | Path, top: str | Path, config: dict[str, Any], look_alikes: Iterable[str]) -> None:
        self.pattern: re.Pattern[str] = config["keyPattern"]
        self.look_alikes = frozenset(name.casefold() for name in look_alikes)
        directories = dict.fromkeys(Path(checkout) / config["ticketsDir"] for checkout in (root, top))
        names = dict.fromkeys(name for directory in directories for name in self._names(directory))
        self.known = [ScrubEntry(self.CATEGORY, name) for name in names if self._is_known(name)]
        prefixes = dict.fromkeys(match[1] for name in names if self._is_known(name) and (match := self.NUMBERED.fullmatch(name)))
        self.numbered = [re.compile(rf"(?<![^\W_]){re.escape(prefix)}-\d+", re.IGNORECASE) for prefix in prefixes]

    def matches(self, text: str) -> list[str]:
        """The keys in `text`, each once whatever its case; a known key is spelled like its directory."""
        visible = unicodedata.normalize("NFKC", "\n".join(line for _, line in ScannedText(text).lines()))
        found = [
            *(entry.text for entry in self.known if entry.matches(text)),
            *(match[0] for pattern in self.numbered for match in pattern.finditer(visible)),
            *self._by_pattern(visible),
            *self.GITHUB.findall(visible),
        ]
        first: dict[str, str] = {}
        for key in found:
            first.setdefault(key.casefold(), key)
        return [key for folded, key in first.items() if folded not in self.look_alikes]

    def _by_pattern(self, text: str) -> Iterator[str]:
        """The shortest pieces that `keyPattern` accepts, from whole word to whole word of a run such as `fix-PROJ-1`."""
        if self.pattern.search(self.PLAIN_WORD):
            return
        for run in self.RUN.findall(text):
            words = [match.span() for match in self.WORD.finditer(run)]
            position = 0
            while position < len(words):
                start = words[position][0]
                ends = range(position, len(words))
                last = next((index for index in ends if self._is_key(run[start : words[index][1]])), None)
                if last is not None:
                    yield run[start : words[last][1]]
                position = position + 1 if last is None else last + 1

    def _is_key(self, piece: str) -> bool:
        """Whether `piece` has a letter and a digit and is a look-alike, which ends the piece too, or fits `keyPattern`."""
        if not (any(char.isalpha() for char in piece) and any(char.isdigit() for char in piece)):
            return False
        return piece.casefold() in self.look_alikes or self.pattern.search(piece) is not None

    def _is_known(self, name: str) -> bool:
        return not name.isdigit() and name.casefold() not in self.look_alikes and self.pattern.search(name) is not None

    def _names(self, directory: Path) -> list[str]:
        try:
            return sorted(entry.name for entry in directory.iterdir() if entry.is_dir())
        except (FileNotFoundError, NotADirectoryError):
            return []
        except OSError as error:
            raise FeedbackError(f"cannot list the ticket keys of the project: {error}") from error
