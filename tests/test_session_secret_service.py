from services.session_secret_service import SessionSecretStore


def test_session_secret_is_ram_only_and_one_time_pop():
    store = SessionSecretStore(ttl_minutes=5)
    session_id, expires_at = store.put("test-api-key-123456")

    assert expires_at
    assert store.get(session_id) == "test-api-key-123456"
    assert store.pop(session_id) == "test-api-key-123456"
    assert store.get(session_id) is None
