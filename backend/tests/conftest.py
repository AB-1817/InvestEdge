import pytest


@pytest.fixture(autouse=True)
def _reset_shared_state():
    from rate_limiter import InMemoryStore, limiter

    limiter.reset(InMemoryStore())
    yield
