from services.cache_service import CacheService
from storage.database import Database


def test_cache_round_trip_and_tamper_detection(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    cache = CacheService(tmp_path / "cache", database)
    key = cache.build_key("intake", {"sha256": "a" * 64})
    path = cache.save_json("intake", key, {"value": 7})

    assert cache.load_json("intake", key) == {"value": 7}

    path.write_text("tampered", encoding="utf-8")
    assert cache.load_json("intake", key) is None
