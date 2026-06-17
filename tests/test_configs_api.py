import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from ralph.app import create_app
from ralph.schema import validate_config


def valid_config_request(workdir, name="Code review loop"):
    return {
        "name": name,
        "prompt": "Run tests and summarize failures.",
        "max_iterations": 3,
        "termination_condition": None,
        "working_directory": str(workdir),
    }


def test_create_config_writes_sqlite_and_schema_valid_json(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        response = client.post(
            "/api/configs",
            json=valid_config_request(workdir),
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "Code review loop"
    assert payload["prompt"] == "Run tests and summarize failures."
    assert payload["max_iterations"] == 3
    assert payload["termination_condition"] is None
    assert payload["working_directory"] == str(workdir)
    assert payload["status"] == "pending"
    assert payload["current_iteration"] == 0
    assert payload["template_id"] is None
    validate_config(payload)

    config_path = home / "configs" / f"{payload['id']}.json"
    assert json.loads(config_path.read_text(encoding="utf-8")) == payload

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select id, name, status, config_json from configs where id = ?",
            (payload["id"],),
        ).fetchone()

    assert row is not None
    assert row[0] == payload["id"]
    assert row[1] == "Code review loop"
    assert row[2] == "pending"
    assert json.loads(row[3]) == payload


def test_list_configs_returns_created_configs(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        first = client.post(
            "/api/configs",
            json=valid_config_request(workdir, name="First loop"),
        ).json()
        second = client.post(
            "/api/configs",
            json=valid_config_request(workdir, name="Second loop"),
        ).json()

        response = client.get("/api/configs")

    assert response.status_code == 200
    configs = response.json()
    assert {config["id"] for config in configs} == {first["id"], second["id"]}
    assert {config["name"] for config in configs} == {"First loop", "Second loop"}


def test_get_config_returns_created_config(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        created = client.post(
            "/api/configs",
            json=valid_config_request(workdir),
        ).json()

        response = client.get(f"/api/configs/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_update_config_syncs_sqlite_and_json_file(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    original_workdir = tmp_path / "project"
    updated_workdir = tmp_path / "updated-project"
    original_workdir.mkdir()
    updated_workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        created = client.post(
            "/api/configs",
            json=valid_config_request(original_workdir),
        ).json()

        response = client.put(
            f"/api/configs/{created['id']}",
            json={
                "name": "Updated loop",
                "prompt": "Run lint and fix actionable failures.",
                "max_iterations": 5,
                "termination_condition": "Stop after a clean test run.",
                "working_directory": str(updated_workdir),
            },
        )

    assert response.status_code == 200
    updated = response.json()
    assert updated["id"] == created["id"]
    assert updated["name"] == "Updated loop"
    assert updated["prompt"] == "Run lint and fix actionable failures."
    assert updated["max_iterations"] == 5
    assert updated["termination_condition"] == "Stop after a clean test run."
    assert updated["working_directory"] == str(updated_workdir)
    assert updated["status"] == "pending"
    assert updated["current_iteration"] == 0
    assert updated["template_id"] is None
    assert updated["created_at"] == created["created_at"]
    validate_config(updated)

    config_path = home / "configs" / f"{created['id']}.json"
    assert json.loads(config_path.read_text(encoding="utf-8")) == updated

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select name, status, config_json, updated_at from configs where id = ?",
            (created["id"],),
        ).fetchone()

    assert row is not None
    assert row[0] == "Updated loop"
    assert row[1] == "pending"
    assert json.loads(row[2]) == updated
    assert row[3] == updated["updated_at"]


@pytest.mark.parametrize(
    ("status", "expected_status"),
    [
        ("paused", "paused"),
        ("running", "running"),
        ("completed", "completed"),
    ],
)
def test_update_config_status_syncs_sqlite_and_json_file(
    tmp_path, monkeypatch, status, expected_status
):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        created = client.post(
            "/api/configs",
            json=valid_config_request(workdir),
        ).json()

        response = client.patch(
            f"/api/configs/{created['id']}/status",
            json={"status": status},
        )

    assert response.status_code == 200
    updated = response.json()
    assert updated["id"] == created["id"]
    assert updated["status"] == expected_status
    assert updated["prompt"] == created["prompt"]
    assert updated["current_iteration"] == 0
    assert updated["updated_at"] != created["updated_at"]
    validate_config(updated)

    config_path = home / "configs" / f"{created['id']}.json"
    assert json.loads(config_path.read_text(encoding="utf-8")) == updated

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select status, config_json from configs where id = ?",
            (created["id"],),
        ).fetchone()

    assert row is not None
    assert row[0] == expected_status
    assert json.loads(row[1]) == updated


def test_pause_edit_resume_cycle_persists_through_api_layer(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        created = client.post(
            "/api/configs",
            json=valid_config_request(workdir),
        ).json()
        paused = client.patch(
            f"/api/configs/{created['id']}/status",
            json={"status": "paused"},
        ).json()
        edited = client.put(
            f"/api/configs/{created['id']}",
            json={
                "name": paused["name"],
                "prompt": "Run lint only before the next iteration.",
                "max_iterations": paused["max_iterations"],
                "termination_condition": paused["termination_condition"],
                "working_directory": paused["working_directory"],
            },
        ).json()
        resumed_response = client.patch(
            f"/api/configs/{created['id']}/status",
            json={"status": "running"},
        )

    assert resumed_response.status_code == 200
    resumed = resumed_response.json()
    assert paused["status"] == "paused"
    assert edited["status"] == "paused"
    assert resumed["status"] == "running"
    assert resumed["prompt"] == "Run lint only before the next iteration."
    assert resumed["current_iteration"] == 0
    validate_config(resumed)

    config_path = home / "configs" / f"{created['id']}.json"
    assert json.loads(config_path.read_text(encoding="utf-8")) == resumed

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select status, config_json from configs where id = ?",
            (created["id"],),
        ).fetchone()

    assert row is not None
    assert row[0] == "running"
    assert json.loads(row[1]) == resumed


def test_delete_config_removes_sqlite_row_and_json_file(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        created = client.post(
            "/api/configs",
            json=valid_config_request(workdir),
        ).json()
        config_path = home / "configs" / f"{created['id']}.json"
        assert config_path.is_file()

        response = client.delete(f"/api/configs/{created['id']}")

    assert response.status_code == 204
    assert not config_path.exists()
    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select id from configs where id = ?",
            (created["id"],),
        ).fetchone()
    assert row is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload, tmp_path: payload.pop("prompt"),
        lambda payload, tmp_path: payload.__setitem__(
            "working_directory", str(tmp_path / "missing")
        ),
        lambda payload, tmp_path: payload.__setitem__("working_directory", "relative/path"),
    ],
)
def test_create_config_rejects_invalid_input(tmp_path, monkeypatch, mutate):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))
    payload = valid_config_request(workdir)
    mutate(payload, tmp_path)

    app = create_app()
    with TestClient(app) as client:
        response = client.post("/api/configs", json=payload)

    assert response.status_code == 422


def test_config_endpoints_return_404_for_missing_config(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))
    missing_id = "550e8400-e29b-41d4-a716-446655440000"

    app = create_app()
    with TestClient(app) as client:
        get_response = client.get(f"/api/configs/{missing_id}")
        put_response = client.put(
            f"/api/configs/{missing_id}",
            json=valid_config_request(workdir),
        )
        delete_response = client.delete(f"/api/configs/{missing_id}")

    assert get_response.status_code == 404
    assert put_response.status_code == 404
    assert delete_response.status_code == 404
