"""Explicit mocks for unrelated offline regression tests; never used by the app."""
from contextlib import ExitStack, contextmanager
from unittest.mock import patch
from agent.safety import SafetyResult


def allowed(*args, **kwargs):
    return SafetyResult(intent='search', emotion='neutral', risk_flags=[], decision='allow', reason_code='normal')


@contextmanager
def mock_safety():
    with ExitStack() as stack:
        stack.enter_context(patch('agent.safety.classify', side_effect=allowed))
        stack.enter_context(patch('backend.safety.classify', side_effect=allowed))
        yield
