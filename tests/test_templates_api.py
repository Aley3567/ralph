import json
import sqlite3

from fastapi.testclient import TestClient

from ralph.app import create_app


def valid_config_request(workdir, name="Code review loop"):
    return {
        "name": name,
        "prompt": "Run tests and summarize failures.",
        "max_iterations": 3,
        "termination_condition": None,
        "working_directory": str(workdir),
    }


def test_startup_loads_three_preset_templates_into_files_and_sqlite(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app):
        pass

    template_files = sorted((home / "templates").glob("*.json"))
    assert len(template_files) == 3

    templates = [json.loads(path.read_text(encoding="utf-8")) for path in template_files]
    assert {template["name"] for template in templates} == {
        "Code Quality Check",
        "Generic Automation",
        "ML Experiment Loop",
    }
    assert all(template["is_preset"] is True for template in templates)
    assert all(template["is_template"] is True for template in templates)

    with sqlite3.connect(home / "ralph.db") as connection:
        rows = connection.execute(
            "select id, name, template_json from templates order by name"
        ).fetchall()

    assert len(rows) == 3
    assert {row[1] for row in rows} == {template["name"] for template in templates}
    assert all(json.loads(row[2])["is_preset"] is True for row in rows)


def test_list_templates_returns_presets_first(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/templates")

    assert response.status_code == 200
    templates = response.json()
    assert [template["name"] for template in templates[:3]] == [
        "Code Quality Check",
        "Generic Automation",
        "ML Experiment Loop",
    ]
    assert all(template["is_preset"] is True for template in templates[:3])


def test_create_user_template_from_config_strips_runtime_fields(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        response = client.post(
            "/api/templates",
            json={
                "config_id": config["id"],
                "name": "Reusable review",
                "description": "Review loop with project defaults.",
            },
        )

    assert response.status_code == 201
    template = response.json()
    assert template["id"] != config["id"]
    assert template["name"] == "Reusable review"
    assert template["description"] == "Review loop with project defaults."
    assert template["prompt"] == config["prompt"]
    assert template["max_iterations"] == config["max_iterations"]
    assert template["termination_condition"] == config["termination_condition"]
    assert template["working_directory"] == config["working_directory"]
    assert template["is_template"] is True
    assert template["is_preset"] is False
    assert "status" not in template
    assert "current_iteration" not in template
    assert "template_id" not in template

    template_path = home / "templates" / f"{template['id']}.json"
    assert json.loads(template_path.read_text(encoding="utf-8")) == template

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select template_json from templates where id = ?",
            (template["id"],),
        ).fetchone()
    assert row is not None
    assert json.loads(row[0]) == template


def test_create_config_from_template_prefills_config_fields(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post(
            "/api/configs",
            json=valid_config_request(workdir, name="Template source"),
        ).json()
        template = client.post(
            "/api/templates",
            json={
                "config_id": config["id"],
                "name": "Reusable source",
                "description": "Creates matching loop configs.",
            },
        ).json()

        response = client.post(f"/api/configs/from-template/{template['id']}")

    assert response.status_code == 201
    created = response.json()
    assert created["id"] != config["id"]
    assert created["name"] == template["name"]
    assert created["prompt"] == template["prompt"]
    assert created["max_iterations"] == template["max_iterations"]
    assert created["termination_condition"] == template["termination_condition"]
    assert created["working_directory"] == template["working_directory"]
    assert created["status"] == "pending"
    assert created["current_iteration"] == 0
    assert created["template_id"] == template["id"]

    config_path = home / "configs" / f"{created['id']}.json"
    assert json.loads(config_path.read_text(encoding="utf-8")) == created


def test_update_template_rejects_presets_and_allows_user_templates(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    original_workdir = tmp_path / "project"
    updated_workdir = tmp_path / "updated-project"
    original_workdir.mkdir()
    updated_workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        preset = client.get("/api/templates").json()[0]
        config = client.post(
            "/api/configs",
            json=valid_config_request(original_workdir, name="Source loop"),
        ).json()
        template = client.post(
            "/api/templates",
            json={"config_id": config["id"], "description": "Original description."},
        ).json()

        preset_response = client.put(
            f"/api/templates/{preset['id']}",
            json={
                "name": "Edited preset",
                "description": "Should be rejected.",
                "prompt": preset["prompt"],
                "max_iterations": preset["max_iterations"],
                "termination_condition": preset["termination_condition"],
                "working_directory": preset["working_directory"],
            },
        )
        user_response = client.put(
            f"/api/templates/{template['id']}",
            json={
                "name": "Updated template",
                "description": "Updated description.",
                "prompt": "Run focused checks.",
                "max_iterations": 2,
                "termination_condition": "Stop after checks are clean.",
                "working_directory": str(updated_workdir),
            },
        )

    assert preset_response.status_code == 403
    assert user_response.status_code == 200
    updated = user_response.json()
    assert updated["id"] == template["id"]
    assert updated["name"] == "Updated template"
    assert updated["description"] == "Updated description."
    assert updated["prompt"] == "Run focused checks."
    assert updated["max_iterations"] == 2
    assert updated["termination_condition"] == "Stop after checks are clean."
    assert updated["working_directory"] == str(updated_workdir)
    assert updated["is_preset"] is False

    template_path = home / "templates" / f"{template['id']}.json"
    assert json.loads(template_path.read_text(encoding="utf-8")) == updated


def test_delete_template_rejects_presets_and_removes_user_templates(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        preset = client.get("/api/templates").json()[0]
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        template = client.post(
            "/api/templates",
            json={"config_id": config["id"], "description": "Delete me."},
        ).json()
        template_path = home / "templates" / f"{template['id']}.json"
        assert template_path.is_file()

        preset_response = client.delete(f"/api/templates/{preset['id']}")
        user_response = client.delete(f"/api/templates/{template['id']}")

    assert preset_response.status_code == 403
    assert user_response.status_code == 204
    assert not template_path.exists()

    with sqlite3.connect(home / "ralph.db") as connection:
        row = connection.execute(
            "select id from templates where id = ?",
            (template["id"],),
        ).fetchone()
    assert row is None


def test_clone_template_creates_user_copy_with_copy_suffix(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        source = client.get("/api/templates").json()[0]
        response = client.post(f"/api/templates/{source['id']}/clone")

    assert response.status_code == 201
    clone = response.json()
    assert clone["id"] != source["id"]
    assert clone["name"] == f"{source['name']} (Copy)"
    assert clone["description"] == source["description"]
    assert clone["prompt"] == source["prompt"]
    assert clone["max_iterations"] == source["max_iterations"]
    assert clone["termination_condition"] == source["termination_condition"]
    assert clone["working_directory"] == source["working_directory"]
    assert clone["is_template"] is True
    assert clone["is_preset"] is False

    template_path = home / "templates" / f"{clone['id']}.json"
    assert json.loads(template_path.read_text(encoding="utf-8")) == clone
