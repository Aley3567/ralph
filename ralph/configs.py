import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Literal, Optional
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


class ConfigStatusUpdate(BaseModel):
    status: Literal["running", "paused", "completed"]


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


def list_configs(db_path: Path) -> list[ConfigPayload]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "select config_json from configs order by created_at asc"
        ).fetchall()
    return [json.loads(row[0]) for row in rows]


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


def update_config_status(
    home: Path, db_path: Path, config_id: str, request: ConfigStatusUpdate
) -> Optional[ConfigPayload]:
    existing = get_config(db_path, config_id)
    if existing is None:
        return None

    payload: ConfigPayload = {
        **existing,
        "status": request.status,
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
