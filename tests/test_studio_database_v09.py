from storage.database import Database


def test_v09_database_creates_studio_tables(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    connection = database.connect()
    try:
        names = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        version = connection.execute(
            "SELECT value FROM app_meta WHERE key='schema_version'"
        ).fetchone()["value"]
    finally:
        connection.close()

    assert {
        "review_versions",
        "studio_figures",
        "claim_provenance",
        "section_approvals",
    } <= names
    assert version == "2"
