import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Union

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
    query += " order by run_id asc, iteration asc"

    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()
    return [json.loads(row[0]) for row in rows]


def summarize_results(
    home: Path, db_path: Path, config_id: str
) -> dict[str, Union[int, float]]:
    results = list_results(home, db_path, config_id)
    total_duration = sum(_duration_seconds(result) for result in results)
    total_iterations = len(results)
    return {
        "total_iterations": total_iterations,
        "success_count": sum(1 for result in results if result["status"] == "success"),
        "failure_count": sum(1 for result in results if result["status"] != "success"),
        "total_duration_seconds": total_duration,
        "average_duration_seconds": round(total_duration / total_iterations, 2)
        if total_iterations
        else 0,
    }


def export_results_payload(
    home: Path, db_path: Path, config: ResultPayload
) -> dict[str, Any]:
    return {
        "config": config,
        "stats": summarize_results(home, db_path, config["id"]),
        "results": list_results(home, db_path, config["id"]),
    }


def export_results_markdown(home: Path, db_path: Path, config: ResultPayload) -> str:
    results = list_results(home, db_path, config["id"])
    stats = summarize_results(home, db_path, config["id"])
    lines = [
        f"# Ralph Results: {config['name']}",
        "",
        "## Config Summary",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Name | {config['name']} |",
        f"| Status | {config['status']} |",
        f"| Working Directory | {config['working_directory']} |",
        f"| Max Iterations | {config['max_iterations']} |",
        f"| Current Iteration | {config['current_iteration']} |",
        f"| Template ID | {config.get('template_id') or ''} |",
        "",
        "## Stats",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Iterations | {stats['total_iterations']} |",
        f"| Success Count | {stats['success_count']} |",
        f"| Failure Count | {stats['failure_count']} |",
        f"| Total Duration | {stats['total_duration_seconds']}s |",
        f"| Average Iteration Time | {stats['average_duration_seconds']}s |",
        "",
        "## Iteration Table",
        "",
        "| Run ID | Iteration | Status | Duration | Completed At |",
        "| --- | ---: | --- | ---: | --- |",
    ]
    for result in results:
        lines.append(
            "| {run_id} | {iteration} | {status} | {duration}s | {completed_at} |".format(
                run_id=result["run_id"],
                iteration=result["iteration"],
                status=result["status"],
                duration=_duration_seconds(result),
                completed_at=result["completed_at"],
            )
        )

    lines.extend(["", "## Results", ""])
    if not results:
        lines.append("No results yet.")
    for result in results:
        lines.extend(
            [
                f"### {result['run_id']} / Iteration {result['iteration']}",
                "",
                f"- Status: {result['status']}",
                f"- Duration: {_duration_seconds(result)}s",
                f"- Completed At: {result['completed_at']}",
                "",
                result["result"],
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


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


def _duration_seconds(result: ResultPayload) -> int:
    started = _parse_iso_timestamp(result["started_at"])
    completed = _parse_iso_timestamp(result["completed_at"])
    return max(0, round((completed - started).total_seconds()))


def _parse_iso_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
