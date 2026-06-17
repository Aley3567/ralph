import json
import sqlite3
import logging

from fastapi.testclient import TestClient

from ralph.app import create_app


def valid_config_request(workdir):
    return {
        "name": "Code review loop",
        "prompt": "Run tests and summarize failures.",
        "max_iterations": 3,
        "termination_condition": None,
        "working_directory": str(workdir),
    }


def write_result(home, config_id, **overrides):
    payload = {
        "run_id": "550e8400-e29b-41d4-a716-446655440001",
        "config_id": config_id,
        "iteration": 1,
        "prompt_used": "Run tests and summarize failures.",
        "result": "All tests passed.",
        "status": "success",
        "started_at": "2026-06-18T09:00:00Z",
        "completed_at": "2026-06-18T09:00:05Z",
        "metadata": {},
    }
    payload.update(overrides)
    result_dir = home / "results" / payload["run_id"]
    result_dir.mkdir(parents=True, exist_ok=True)
    result_path = result_dir / f"{payload['iteration']}.json"
    result_path.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def test_get_config_results_ingests_result_files(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        result = write_result(home, config["id"])

        response = client.get(f"/api/configs/{config['id']}/results")

    assert response.status_code == 200
    assert response.json() == [result]


def test_get_config_results_deduplicates_same_run_iteration(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        result = write_result(home, config["id"])

        first_response = client.get(f"/api/configs/{config['id']}/results")
        second_response = client.get(f"/api/configs/{config['id']}/results")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert first_response.json() == [result]
    assert second_response.json() == [result]


def test_get_config_results_returns_results_ordered_by_iteration(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        third = write_result(
            home,
            config["id"],
            run_id="550e8400-e29b-41d4-a716-446655440003",
            iteration=3,
            result="Third iteration.",
            started_at="2026-06-18T09:02:00Z",
            completed_at="2026-06-18T09:02:05Z",
        )
        first = write_result(
            home,
            config["id"],
            run_id="550e8400-e29b-41d4-a716-446655440001",
            iteration=1,
            result="First iteration.",
            started_at="2026-06-18T09:00:00Z",
            completed_at="2026-06-18T09:00:05Z",
        )
        second = write_result(
            home,
            config["id"],
            run_id="550e8400-e29b-41d4-a716-446655440002",
            iteration=2,
            result="Second iteration.",
            started_at="2026-06-18T09:01:00Z",
            completed_at="2026-06-18T09:01:05Z",
        )

        response = client.get(f"/api/configs/{config['id']}/results")

    assert response.status_code == 200
    assert response.json() == [first, second, third]


def test_get_config_results_filters_by_since_timestamp(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        write_result(
            home,
            config["id"],
            run_id="550e8400-e29b-41d4-a716-446655440001",
            iteration=1,
            result="Before checkpoint.",
            started_at="2026-06-18T09:00:00Z",
            completed_at="2026-06-18T09:00:05Z",
        )
        after = write_result(
            home,
            config["id"],
            run_id="550e8400-e29b-41d4-a716-446655440002",
            iteration=2,
            result="After checkpoint.",
            started_at="2026-06-18T09:01:00Z",
            completed_at="2026-06-18T09:01:05Z",
        )

        response = client.get(
            f"/api/configs/{config['id']}/results",
            params={"since": "2026-06-18T09:00:05Z"},
        )

    assert response.status_code == 200
    assert response.json() == [after]


def test_get_config_results_reports_malformed_json_without_persisting_it(
    tmp_path, monkeypatch, caplog
):
    home = tmp_path / "ralph-home"
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.setenv("RALPH_HOME", str(home))
    caplog.set_level(logging.WARNING)

    app = create_app()
    with TestClient(app) as client:
        config = client.post("/api/configs", json=valid_config_request(workdir)).json()
        result_dir = home / "results" / "550e8400-e29b-41d4-a716-446655440099"
        result_dir.mkdir(parents=True)
        (result_dir / "2.json").write_text("{not valid json", encoding="utf-8")

        response = client.get(f"/api/configs/{config['id']}/results")

    assert response.status_code == 200
    assert response.json() == [
        {
            "run_id": "550e8400-e29b-41d4-a716-446655440099",
            "config_id": config["id"],
            "iteration": 2,
            "prompt_used": "",
            "result": "Parse error: result file is not valid JSON.",
            "status": "error",
            "started_at": "",
            "completed_at": "",
            "metadata": {
                "parse_error": True,
                "path": str(result_dir / "2.json"),
            },
        }
    ]
    assert "Skipping malformed result file" in caplog.text

    with sqlite3.connect(home / "ralph.db") as connection:
        rows = connection.execute("select result_json from results").fetchall()
    assert rows == []
