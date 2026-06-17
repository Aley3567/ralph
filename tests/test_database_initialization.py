import sqlite3

from ralph.database import initialize_database
from ralph.home import initialize_ralph_home


def test_initialize_database_creates_required_tables(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path / "ralph-home"))
    home = initialize_ralph_home()

    db_path = initialize_database(home)

    assert db_path == home / "ralph.db"
    assert db_path.is_file()

    with sqlite3.connect(db_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "select name from sqlite_master where type = 'table'"
            )
        }

    assert {"configs", "results", "templates"}.issubset(table_names)
