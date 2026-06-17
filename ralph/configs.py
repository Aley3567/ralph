import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from ralph.schema import validate_config


ConfigPayload = Dict[str, Any]


class ConfigCreate(BaseModel):
    name: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    max_iterations: int = Field(ge=1)
    termination_condition: Optional[str] = None
    working_directory: str = Field(min_length=1)

    @field_validator("working_directory")
    @classmethod
    def working_directory_must_exist(cls, value: str) -> str:
        path = Path(value).expanduser()
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("working_directory must be an existing absolute directory")
        return str(path)


def create_config(home: Path, db_path: Path, request: ConfigCreate) -> ConfigPayload:
    now = _utc_now()
    payload: ConfigPayload = {
        "id": str(uuid4()),
        "name": request.name,
        "prompt": request.prompt,
        "max_iterations": request.max_iterations,
        "termination_condition": request.termination_condition,
        "working_directory": request.working_directory,
        "status": "pending",
        "current_iteration": 0,
        "template_id": None,
        "created_at": now,
        "updated_at": now,
    }
    validate_config(payload)
    _write_config_file(home, payload)
    _insert_config(db_path, payload)
    return payload


def create_config_from_template(
    home: Path, db_path: Path, template: ConfigPayload
) -> ConfigPayload:
    now = _utc_now()
    payload: ConfigPayload = {
        "id": str(uuid4()),
        "name": template["name"],
        "prompt": template["prompt"],
        "max_iterations": template["max_iterations"],
        "termination_condition": template.get("termination_condition"),
        "working_directory": template["working_directory"],
        "status": "pending",
        "current_iteration": 0,
        "template_id": template["id"],
        "created_at": now,
        "updated_at": now,
    }
    validate_config(payload)
    _write_config_file(home, payload)
    _insert_config(db_path, payload)
    return payload


def list_configs(
    db_path: Path,
    *,
    status: Optional[str] = None,
    template_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    q: Optional[str] = None,
) -> list[ConfigPayload]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "select config_json from configs order by created_at asc"
        ).fetchall()
    configs = [json.loads(row[0]) for row in rows]
    return [
        config
        for config in configs
        if _matches_config_filters(
            config,
            status=status,
            template_id=template_id,
            from_date=from_date,
            to_date=to_date,
            q=q,
        )
    ]


def get_config(db_path: Path, config_id: str) -> Optional[ConfigPayload]:
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select config_json from configs where id = ?",
            (config_id,),
        ).fetchone()
    if row is None:
        return None
    return json.loads(row[0])


def update_config(
    home: Path, db_path: Path, config_id: str, request: ConfigCreate
) -> Optional[ConfigPayload]:
    existing = get_config(db_path, config_id)
    if existing is None:
        return None

    payload: ConfigPayload = {
        **existing,
        "name": request.name,
        "prompt": request.prompt,
        "max_iterations": request.max_iterations,
        "termination_condition": request.termination_condition,
        "working_directory": request.working_directory,
        "updated_at": _utc_now(),
    }
    validate_config(payload)
    _write_config_file(home, payload)
    _update_config_row(db_path, payload)
    return payload


def delete_config(home: Path, db_path: Path, config_id: str) -> bool:
    existing = get_config(db_path, config_id)
    if existing is None:
        return False

    with sqlite3.connect(db_path) as connection:
        connection.execute("delete from configs where id = ?", (config_id,))
        connection.commit()
    (home / "configs" / f"{config_id}.json").unlink(missing_ok=True)
    return True


def _insert_config(db_path: Path, payload: ConfigPayload) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            insert into configs (id, name, status, config_json, created_at, updated_at)
            values (?, ?, ?, ?, ?, ?)
            """,
            (
                payload["id"],
                payload["name"],
                payload["status"],
                json.dumps(payload, sort_keys=True),
                payload["created_at"],
                payload["updated_at"],
            ),
        )
        connection.commit()


def _update_config_row(db_path: Path, payload: ConfigPayload) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            update configs
            set name = ?, status = ?, config_json = ?, updated_at = ?
            where id = ?
            """,
            (
                payload["name"],
                payload["status"],
                json.dumps(payload, sort_keys=True),
                payload["updated_at"],
                payload["id"],
            ),
        )
        connection.commit()


def _write_config_file(home: Path, payload: ConfigPayload) -> None:
    config_path = home / "configs" / f"{payload['id']}.json"
    config_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _matches_config_filters(
    config: ConfigPayload,
    *,
    status: Optional[str],
    template_id: Optional[str],
    from_date: Optional[str],
    to_date: Optional[str],
    q: Optional[str],
) -> bool:
    if status and config["status"] != status:
        return False
    if template_id and config.get("template_id") != template_id:
        return False

    created_at = config["created_at"]
    if from_date and created_at < _start_of_day(from_date):
        return False
    if to_date and created_at > _end_of_day(to_date):
        return False

    if q and q.strip():
        needle = q.strip().casefold()
        haystack = f"{config['name']} {config['prompt']}".casefold()
        if needle not in haystack:
            return False

    return True


def _start_of_day(value: str) -> str:
    if "T" in value:
        return value
    return f"{value}T00:00:00Z"


def _end_of_day(value: str) -> str:
    if "T" in value:
        return value
    return f"{value}T23:59:59Z"
