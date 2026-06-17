import json
import logging
import sqlite3
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Dict, Optional

from ralph.schema import SchemaValidationError, validate_result


ResultPayload = Dict[str, Any]
LOGGER = logging.getLogger(__name__)


def list_results(
    home: Path, db_path: Path, config_id: str, since: Optional[str] = None
) -> list[ResultPayload]:
    parse_errors = ingest_results(home, db_path, config_id=config_id)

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
    results = [json.loads(row[0]) for row in rows]
    results.extend(parse_errors)
    return sorted(results, key=lambda item: item["iteration"])


def ingest_results(
    home: Path, db_path: Path, *, config_id: Optional[str] = None
) -> list[ResultPayload]:
    parse_errors: list[ResultPayload] = []
    for result_path in sorted((home / "results").glob("*/*.json")):
        try:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            result = validate_result(payload)
        except (JSONDecodeError, OSError, SchemaValidationError) as exc:
            LOGGER.warning("Skipping malformed result file %s: %s", result_path, exc)
            if config_id is not None:
                parse_errors.append(_parse_error_payload(result_path, config_id))
            continue
        _insert_result(db_path, result)
    return parse_errors


def _parse_error_payload(result_path: Path, config_id: str) -> ResultPayload:
    try:
        iteration = int(result_path.stem)
    except ValueError:
        iteration = 0

    return {
        "run_id": result_path.parent.name,
        "config_id": config_id,
        "iteration": iteration,
        "prompt_used": "",
        "result": "Parse error: result file is not valid JSON.",
        "status": "error",
        "started_at": "",
        "completed_at": "",
        "metadata": {
            "parse_error": True,
            "path": str(result_path),
        },
    }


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
