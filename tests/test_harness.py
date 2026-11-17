"""Harness self-checks: prove the safety net is actually in place.

These guard the *test setup itself*. If either fails, no other test result in
this suite can be trusted.
"""
import os


def test_no_real_api_key_reachable_from_tests():
    """Startup copies allowlisted dotenv names without overwriting the environment."""
    from tests.conftest import runtime as app

    assert os.environ["OLLAMA_API_KEY"] == "test-key-not-real"
    assert app.settings.api_key == "test-key-not-real"


def test_tests_run_against_a_temp_database_not_the_live_one():
    from tests.conftest import runtime as app

    assert "agora-tests-" in str(app.store.DB_PATH)
    assert app.store.DB_PATH.name == "test.db"
    assert str(app.store.DB_PATH) != "/Users/nvmmonsalud/Projects/lab/agora/agora.db"


def test_fake_client_is_reachable_as_the_module_seam(fake_client):
    """The seam is a plain module attribute so tests can swap it in."""
    from tests.conftest import runtime as app

    assert app.client is fake_client
