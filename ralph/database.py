import sqlite3
from pathlib import Path
from typing import Optional

from ralph.home import initialize_ralph_home


def initialize_database(home: Optional[Path] = None) -> Path:
    ralph_home = home or initialize_ralph_home()
    db_path = ralph_home / "ralph.db"

    with sqlite3.connect(db_path) as connection:
        connection.execute("pragma foreign_keys = on")
        connection.executescript(
            """
            create table if not exists configs (
                id text primary key,
                name text not null,
                status text not null,
                config_json text not null,
                created_at text not null,
                updated_at text not null
            );

            create table if not exists results (
                id integer primary key autoincrement,
                run_id text not null,
                config_id text not null,
                iteration integer not null,
                status text not null,
                result_json text not null,
                started_at text not null,
                completed_at text not null,
                unique (run_id, iteration)
            );

            create table if not exists templates (
                id text primary key,
                name text not null,
                template_json text not null,
                created_at text not null,
                updated_at text not null
            );
            """
        )
        connection.commit()

    return db_path
