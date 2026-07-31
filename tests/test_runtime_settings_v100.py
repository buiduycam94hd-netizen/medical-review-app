from core.runtime_settings import RuntimeSettings


def test_loopback_runtime_does_not_require_token(monkeypatch):
    monkeypatch.delenv("MEDREVIEW_REQUIRE_TOKEN", raising=False)
    monkeypatch.delenv("MEDREVIEW_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("MEDREVIEW_HOST", "127.0.0.1")

    settings = RuntimeSettings.from_environment()

    assert settings.is_loopback is True
    assert settings.require_access_token is False


def test_non_loopback_without_token_is_rejected(monkeypatch):
    monkeypatch.setenv("MEDREVIEW_HOST", "0.0.0.0")
    monkeypatch.setenv("MEDREVIEW_REQUIRE_TOKEN", "false")
    monkeypatch.delenv("MEDREVIEW_ACCESS_TOKEN", raising=False)

    try:
        RuntimeSettings.from_environment()
    except ValueError as exc:
        assert "Non-loopback" in str(exc)
    else:
        raise AssertionError("Unsafe non-loopback settings were accepted.")
