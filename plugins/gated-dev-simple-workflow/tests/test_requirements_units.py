"""Units of the requirements pass (gated_dev.requirements)."""

import hashlib

import pytest

from gated_dev.requirements.dependency_graph import DependencyGraph
from gated_dev.requirements.requirements_ticket import RequirementsTicket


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


def ticket(text):
    return RequirementsTicket(key="K-1", title="T", text=text, blocked_by=[], eligible=True, done=False)


@pytest.mark.parametrize("same", ["# T\r\n\r\nBody.\r\n", "# T  \n\nBody.\t\n", "\n\n# T\n\nBody.\n\n\n", "  \n# T\n\nBody."])
def test_the_hash_ignores_line_ends_trailing_spaces_and_blank_ends(same):
    assert ticket(same).hash == ticket("# T\n\nBody.").hash


@pytest.mark.parametrize("other", ["# T\nBody.", "# T\n\n Body.", "# T\n\nbody.", "# T\n\nBody.\n\nMore."])
def test_the_hash_of_another_text_differs(other):
    assert ticket(other).hash != ticket("# T\n\nBody.").hash


def test_the_hash_is_the_sha_256_of_the_utf_8_text():
    assert ticket("caf\u00e9\n").hash == hashlib.sha256(b"caf\xc3\xa9").hexdigest()
    assert len(ticket("\ud800").hash) == 64  # a lone surrogate, as JSON can carry one
