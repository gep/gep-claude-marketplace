"""Units of the requirements pass (gated_dev.requirements)."""

import pytest

from gated_dev.requirements.dependency_graph import DependencyGraph


@pytest.mark.parametrize(
    ("edges", "key", "other", "path"),
    [
        ({}, "K-1", "K-1", ["K-1", "K-1"]),
        ({"K-2": ["K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-1"]),
        ({"K-2": ["K-3"], "K-3": ["K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
        # K-2 needs K-3 is declared, K-3 needs K-1 was accepted: the two kinds are one graph to the caller
        ({"K-3": {"K-1": {}}, "K-2": ["K-3"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
        ({"K-1": ["K-2", "K-3"], "K-2": ["K-4"], "K-3": ["K-4"]}, "K-1", "K-4", None),
        ({"K-2": ["K-4"], "K-3": ["K-4"]}, "K-2", "K-3", None),
        ({"K-1": ["K-2"]}, "K-1", "K-2", None),
        # a cycle elsewhere: the search ends
        ({"K-2": ["K-3"], "K-3": ["K-2"]}, "K-1", "K-2", None),
        ({"K-2": ["K-3"], "K-3": ["K-2", "K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
    ],
)
def test_the_cycle_that_an_edge_would_close(edges, key, other, path):
    assert DependencyGraph(edges).cycle(key, other) == path
