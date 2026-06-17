import json
import sqlite3
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from ralph.configs import get_config

TemplatePayload = Dict[str, Any]
RUNTIME_TEMPLATE_FIELDS = {"status", "current_iteration", "template_id"}


class TemplateCreate(BaseModel):
    config_id: str = Field(min_length=1)
    name: Optional[str] = Field(default=None, min_length=1)
    description: str = ""


class TemplateUpdate(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""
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


class PresetTemplateError(Exception):
    pass


def initialize_templates(home: Path, db_path: Path) -> None:
    preset_package = resources.files("ralph.preset_templates")
    now = _utc_now()

    for preset_file in preset_package.iterdir():
        if not preset_file.name.endswith(".json"):
            continue

        with resources.as_file(preset_file) as source:
            payload = json.loads(source.read_text(encoding="utf-8"))

        payload["working_directory"] = str(home)
        payload.setdefault("created_at", now)
        payload.setdefault("updated_at", now)

        _write_template_file(home, payload)
        _upsert_template(db_path, payload)


def list_templates(db_path: Path) -> list[TemplatePayload]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute("select template_json from templates").fetchall()

    templates = [json.loads(row[0]) for row in rows]
    return sorted(
        templates,
        key=lambda template: (
            0 if template.get("is_preset") else 1,
            template.get("created_at", ""),
            template["name"],
        ),
    )


def get_template(db_path: Path, template_id: str) -> Optional[TemplatePayload]:
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "select template_json from templates where id = ?",
            (template_id,),
        ).fetchone()
    if row is None:
        return None
    return json.loads(row[0])


def create_template_from_config(
    home: Path, db_path: Path, request: TemplateCreate
) -> Optional[TemplatePayload]:
    config = get_config(db_path, request.config_id)
    if config is None:
        return None

    now = _utc_now()
    template = {
        key: value for key, value in config.items() if key not in RUNTIME_TEMPLATE_FIELDS
    }
    template.update(
        {
            "id": str(uuid4()),
            "name": request.name or config["name"],
            "description": request.description,
            "is_template": True,
            "is_preset": False,
            "created_at": now,
            "updated_at": now,
        }
    )

    _write_template_file(home, template)
    _upsert_template(db_path, template)
    return template


def update_template(
    home: Path, db_path: Path, template_id: str, request: TemplateUpdate
) -> Optional[TemplatePayload]:
    existing = get_template(db_path, template_id)
    if existing is None:
        return None
    if existing.get("is_preset"):
        raise PresetTemplateError()

    template = {
        **existing,
        "name": request.name,
        "description": request.description,
        "prompt": request.prompt,
        "max_iterations": request.max_iterations,
        "termination_condition": request.termination_condition,
        "working_directory": request.working_directory,
        "updated_at": _utc_now(),
    }
    _write_template_file(home, template)
    _upsert_template(db_path, template)
    return template


def delete_template(home: Path, db_path: Path, template_id: str) -> bool:
    existing = get_template(db_path, template_id)
    if existing is None:
        return False
    if existing.get("is_preset"):
        raise PresetTemplateError()

    with sqlite3.connect(db_path) as connection:
        connection.execute("delete from templates where id = ?", (template_id,))
        connection.commit()
    (home / "templates" / f"{template_id}.json").unlink(missing_ok=True)
    return True


def clone_template(home: Path, db_path: Path, template_id: str) -> Optional[TemplatePayload]:
    source = get_template(db_path, template_id)
    if source is None:
        return None

    now = _utc_now()
    clone = {
        **source,
        "id": str(uuid4()),
        "name": f"{source['name']} (Copy)",
        "is_template": True,
        "is_preset": False,
        "created_at": now,
        "updated_at": now,
    }
    _write_template_file(home, clone)
    _upsert_template(db_path, clone)
    return clone


def _write_template_file(home: Path, payload: TemplatePayload) -> None:
    template_path = home / "templates" / f"{payload['id']}.json"
    template_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _upsert_template(db_path: Path, payload: TemplatePayload) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            insert into templates (id, name, template_json, created_at, updated_at)
            values (?, ?, ?, ?, ?)
            on conflict(id) do update set
                name = excluded.name,
                template_json = excluded.template_json,
                updated_at = excluded.updated_at
            """,
            (
                payload["id"],
                payload["name"],
                json.dumps(payload, sort_keys=True),
                payload["created_at"],
                payload["updated_at"],
            ),
        )
        connection.commit()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
