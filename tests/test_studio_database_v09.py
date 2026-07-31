from storage.database import Database


def test_v100_database_keeps_studio_tables_and_adds_release_audits(tmp_path):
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
        "release_audits",
    } <= names
    assert version == "3"
