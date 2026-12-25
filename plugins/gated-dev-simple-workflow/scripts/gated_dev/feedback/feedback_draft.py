"""One feedback as it would be sent: what the stop shows and what the digest stands for."""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, ClassVar


@dataclass(frozen=True)
class FeedbackDraft:
    """A new issue (`action` `NEW`, `issue` None) or a comment (`COMMENT`) on `issue` (`number`, `title`, `url`) of `repo`.

    `account` posts it; `body` is the body of the new issue or of the comment.
    """

    NEW: ClassVar[str] = "new"
    COMMENT: ClassVar[str] = "comment"
    MIN_FENCE: ClassVar[int] = 3
    TILDES: ClassVar[re.Pattern[str]] = re.compile("~+")

    repo: str
    action: str
    issue: dict[str, Any] | None
    account: str
    title: str
    body: str

    def digest(self) -> str:
        """The SHA-256 of all of the draft, as hex."""
        issue = None if self.issue is None else [self.issue[name] for name in ("number", "title", "url")]
        content = [self.repo, self.action, issue, self.account, self.title, self.body]
        return hashlib.sha256(json.dumps(content).encode("ascii")).hexdigest()

    def shown(self) -> str:
        """The text of the stop: where it goes, who posts it, the title, and the body unchanged in a tilde fence."""
        longest = max(map(len, self.TILDES.findall(self.body)), default=0)
        fence = "~" * max(self.MIN_FENCE, longest + 1)
        action = "new issue"
        if self.action == self.COMMENT:
            action = f'comment on issue #{self.issue["number"]} "{self.issue["title"]}" ({self.issue["url"]})'
        head = [f"Repository: {self.repo}", f"Action: {action}", f"Account: {self.account}", f"Title: {self.title}", ""]
        return "\n".join([*head, fence, self.body, fence])
