"""Which ticket needs which: keeps an accepted dependency from closing a cycle."""

from collections import deque
from collections.abc import Iterable, Mapping


class DependencyGraph:
    """`edges` maps a ticket key to the keys it needs, the declared and the accepted ones together."""

    def __init__(self, edges: Mapping[str, Iterable[str]]) -> None:
        self.edges = {key: list(others) for key, others in edges.items()}

    def cycle(self, key: str, other: str) -> list[str] | None:
        """The shortest cycle that adding "`key` needs `other`" would close, from `key` back to `key`; None when it closes none."""
        if key == other:
            return [key, key]
        paths = deque([[key, other]])
        visited = {other}
        while paths:
            path = paths.popleft()
            for needed in self.edges.get(path[-1], []):
                if needed == key:
                    return [*path, key]
                if needed not in visited:
                    visited.add(needed)
                    paths.append([*path, needed])
        return None
