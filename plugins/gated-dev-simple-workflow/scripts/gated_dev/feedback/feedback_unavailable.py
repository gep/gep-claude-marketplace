"""The FeedbackUnavailable exception of the gated-dev scripts."""

from gated_dev.feedback.feedback_error import FeedbackError


class FeedbackUnavailable(FeedbackError):
    """The target repository or `gh` cannot be used, so the notes stay pending; the message is one line that says why."""
