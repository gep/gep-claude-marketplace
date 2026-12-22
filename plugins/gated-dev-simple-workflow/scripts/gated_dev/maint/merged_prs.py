"""The merged pull requests of the base branch with their review comments, read through `gh` for the bootstrap."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from gated_dev.watch.pr_client import PrClient
from gated_dev.watch.pr_watcher import PrWatcher


class MergedPrs:
    """Reads the pull requests of the repository at `root` through the injected `gh_run`; writes nothing and never raises for `gh`.

    Empty comments and the pipeline's own replies (`PrWatcher.MARKER`) are dropped, every text is cut at `TEXT_LIMIT` characters and
    no author name is taken, only the author's association with the repository.
    """

    TEXT_LIMIT = 2000
    CUT_MARKER = " [cut at 2000 characters]"
    FIELDS = "number,title,url,mergedAt,body,reviews,comments"
    INLINE_JQ = ".[] | {association: .author_association, path: .path, body: .body}"
    FAILURES = (RuntimeError, OSError, ValueError)

    def __init__(self, root: str | Path, gh_run: Callable[..., str], err: Callable[[str], None]) -> None:
        self.root = str(root)
        self.gh_run = gh_run
        self.err = err

    def read(self, base: str, limit: int) -> dict[str, Any]:
        """`{available, prs}`: the last `limit` pull requests merged into `base`, newest merge first.

        When `gh` cannot list them, `available` is False and `prs` is empty. Either kind of failure is one `warning:` line.
        """
        try:
            listed = self._list(base, limit)
        except self.FAILURES as error:
            self._warn("gh could not list the merged pull requests", error, "they are not read")
            return {"available": False, "prs": []}
        newest_first = sorted(listed, key=lambda item: str(item.get("mergedAt") or ""), reverse=True)
        prs = [self._pr(item) for item in newest_first]
        self._add_inline(prs)
        return {"available": True, "prs": prs}

    def _list(self, base: str, limit: int) -> list[Mapping[str, Any]]:
        argv = ["pr", "list", "--state", "merged", "--base", base, "--limit", str(limit), "--json", self.FIELDS]
        listed = json.loads(self.gh_run("gh", argv, cwd=self.root))
        if not (isinstance(listed, list) and all(self._is_pr(item) for item in listed)):
            raise ValueError("gh printed no list of pull requests")
        return listed

    def _is_pr(self, item: Any) -> bool:
        if not isinstance(item, dict) or not isinstance(item.get("number"), int):
            return False
        return all(self._are_objects(item.get(name) or []) for name in ("reviews", "comments"))

    def _are_objects(self, items: Any) -> bool:
        return isinstance(items, list) and all(isinstance(item, dict) for item in items)

    def _pr(self, item: Mapping[str, Any]) -> dict[str, Any]:
        comments = self._comments("review", item.get("reviews") or [], "authorAssociation")
        comments += self._comments("comment", item.get("comments") or [], "authorAssociation")
        return {
            "number": item["number"],
            "title": self._cut(str(item.get("title") or "")),
            "url": str(item.get("url") or ""),
            "mergedAt": item.get("mergedAt"),
            "body": self._cut(str(item.get("body") or "")),
            "comments": comments,
        }

    def _comments(self, kind: str, items: list[Mapping[str, Any]], association: str) -> list[dict[str, str]]:
        """The comments of `kind` among `items`; `association` names the field that holds the author's association."""
        return [
            {
                "kind": kind,
                "state": str(item.get("state") or ""),
                "association": str(item.get(association) or ""),
                "path": str(item.get("path") or ""),
                "body": self._cut(item["body"]),
            }
            for item in items
            if self._counts(item.get("body"))
        ]

    def _counts(self, body: Any) -> bool:
        return isinstance(body, str) and bool(body.strip()) and PrWatcher.MARKER not in body

    def _cut(self, text: str) -> str:
        return text if len(text) <= self.TEXT_LIMIT else text[: self.TEXT_LIMIT] + self.CUT_MARKER

    def _add_inline(self, prs: list[dict[str, Any]]) -> None:
        """Adds the inline review comments PR by PR; the first failure ends the asking."""
        for pr in prs:
            try:
                pr["comments"] += self._comments("inline", self._inline(pr["url"]), "association")
            except self.FAILURES as error:
                self._warn("gh could not read the inline comments", error, "the remaining ones are left out")
                return

    def _inline(self, url: str) -> list[Mapping[str, Any]]:
        ref = PrClient.parse_pr_url(url)
        if ref is None:
            raise ValueError(f"cannot parse PR url {url!r}")
        path = f"repos/{ref['owner']}/{ref['repo']}/pulls/{ref['number']}/comments"
        out = self.gh_run("gh", ["api", path, "--paginate", "--jq", self.INLINE_JQ], cwd=self.root)
        items = [json.loads(line) for line in out.split("\n") if line.strip()]
        if not self._are_objects(items):
            raise ValueError("gh printed no inline comments")
        return items

    def _warn(self, what: str, error: Exception, effect: str) -> None:
        self.err(f"warning: {what} ({' '.join(str(error).split())}); {effect}")
