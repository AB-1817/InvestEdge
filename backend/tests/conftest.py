import pytest


@pytest.fixture(autouse=True)
def _reset_shared_state():
    from chat_service import conversations
    from rate_limiter import InMemoryStore, limiter

    limiter.reset(InMemoryStore())
    conversations.clear()
    yield
