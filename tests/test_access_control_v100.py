from api.access_control import is_request_authorized
from core.runtime_settings import RuntimeSettings


def protected_settings() -> RuntimeSettings:
    return RuntimeSettings(
        host="0.0.0.0",
        port=8000,
        require_access_token=True,
        access_token="a-very-long-test-token",
    )


def test_health_is_public_in_protected_mode():
    assert is_request_authorized(
        path="/api/health",
        provided_token=None,
        settings=protected_settings(),
    )


def test_api_requires_matching_token():
    settings = protected_settings()
    assert not is_request_authorized(
        path="/api/projects",
        provided_token="wrong-token-value",
        settings=settings,
    )
    assert is_request_authorized(
        path="/api/projects",
        provided_token="a-very-long-test-token",
        settings=settings,
    )


def test_static_shell_remains_accessible():
    assert is_request_authorized(
        path="/",
        provided_token=None,
        settings=protected_settings(),
    )
