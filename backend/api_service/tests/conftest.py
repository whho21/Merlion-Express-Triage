"""Shared test configuration for the API test suite."""
import os

import pytest


@pytest.fixture(autouse=True)
def _llm_gate_off_by_default():
    """Keep the optional LLM intent gate disabled unless a test opts in.

    The repo's own .env configures a real model and key; without this fixture the
    Q40a 'uncertain' branch would make live network calls from ordinary tests.
    Setting the env var to '' keeps the keyword-only gate, which is what the
    suite asserts; individual tests may set CAPSTONE_ANSWER_MODEL themselves.
    """
    saved = os.environ.get('CAPSTONE_ANSWER_MODEL')
    os.environ['CAPSTONE_ANSWER_MODEL'] = ''
    yield
    if saved is None:
        os.environ.pop('CAPSTONE_ANSWER_MODEL', None)
    else:
        os.environ['CAPSTONE_ANSWER_MODEL'] = saved
