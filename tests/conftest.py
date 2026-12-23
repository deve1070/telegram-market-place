import os

# must run before any `app` import so Settings picks these up
os.environ.setdefault("BOT_TOKEN", "1:test")
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
if os.environ.get("TEST_REDIS_URL"):
    os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]
os.environ.setdefault("ADMIN_IDS", "9001")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """The checkout limit counts orders per database user id in server memory. Ids restart after each database
    reset, so without this one test's orders would count against the next test's buyer."""
    from app.webapp import api

    api._checkout_log.clear()
    yield
