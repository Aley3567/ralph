import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional

from ralph.schema import validate_result


ResultPayload = Dict[str, Any]


def list_results(
    home: Path, db_path: Path, config_id: str, since: Optional[str] = None
) -> list[ResultPayload]:
    ingest_results(home, db_path)

    query = """
        select result_json from results
        where config_id = ?
    """
    params: list[Any] = [config_id]
    if since is not None:
        query += " and completed_at > ?"
        params.append(since)
    query += " order by iteration asc"

    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()
    return [json.loads(row[0]) for row in rows]


def ingest_results(home: Path, db_path: Path) -> None:
    for result_path in sorted((home / "results").glob("*/*.json")):
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        result = validate_result(payload)
        _insert_result(db_path, result)


def _insert_result(db_path: Path, payload: ResultPayload) -> None:
    with sqlite3.connect(db_path) as connection:
        existing = connection.execute(
            "select id from results where run_id = ? and iteration = ?",
            (payload["run_id"], payload["iteration"]),
        ).fetchone()
        if existing is not None:
            return
        connection.execute(
            """
            insert into results (
                run_id,
                config_id,
                iteration,
                status,
                result_json,
                started_at,
                completed_at
            )
            values (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["run_id"],
                payload["config_id"],
                payload["iteration"],
                payload["status"],
                json.dumps(payload, sort_keys=True),
                payload["started_at"],
                payload["completed_at"],
            ),
        )
        connection.commit()
