import json
from pathlib import Path

import pytest

from ralph.schema import validate_result
from ralph.skill_runner import list_configs, run_config, status_config


CONFIG_ID = "550e8400-e29b-41d4-a716-446655440000"
SECOND_CONFIG_ID = "550e8400-e29b-41d4-a716-446655440010"


def write_config(home, **overrides):
    payload = {
        "id": CONFIG_ID,
        "name": "Code quality loop",
        "prompt": "Run tests and summarize failures.",
        "max_iterations": 1,
        "termination_condition": None,
        "working_directory": "/tmp/project",
        "status": "pending",
        "current_iteration": 0,
        "template_id": None,
        "created_at": "2026-06-17T09:00:00Z",
        "updated_at": "2026-06-17T09:00:00Z",
    }
    payload.update(overrides)
    config_path = home / "configs" / f"{payload['id']}.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(payload), encoding="utf-8")
    return config_path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_run_sets_status_running_before_executing_prompt(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(tmp_path)
    observed = {}

    def fake_executor(prompt, config):
        observed["prompt"] = prompt
        observed["status_at_execution"] = read_json(config_path)["status"]
        observed["working_directory"] = config["working_directory"]
        return "All tests passed."

    run_config(CONFIG_ID, executor=fake_executor)

    assert observed == {
        "prompt": "Run tests and summarize failures.",
        "status_at_execution": "running",
        "working_directory": "/tmp/project",
    }


def test_run_writes_iteration_result_json_that_passes_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    write_config(tmp_path)

    run_config(
        CONFIG_ID,
        executor=lambda prompt, config: "All tests passed.",
        run_id="550e8400-e29b-41d4-a716-446655440001",
    )

    result_path = tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440001" / "1.json"
    result = read_json(result_path)

    assert validate_result(result) == result
    assert result["config_id"] == CONFIG_ID
    assert result["iteration"] == 1
    assert result["prompt_used"] == "Run tests and summarize failures."
    assert result["result"] == "All tests passed."
    assert result["status"] == "success"


def test_run_increments_iteration_and_completes_at_max_iterations(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(tmp_path, max_iterations=2)
    prompts = []

    run_config(
        CONFIG_ID,
        executor=lambda prompt, config: prompts.append(prompt) or f"done {config['current_iteration'] + 1}",
        run_id="550e8400-e29b-41d4-a716-446655440002",
    )

    config = read_json(config_path)

    assert prompts == [
        "Run tests and summarize failures.",
        "Run tests and summarize failures.",
    ]
    assert config["current_iteration"] == 2
    assert config["status"] == "completed"


def test_run_resumes_from_existing_current_iteration(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    write_config(tmp_path, max_iterations=3, current_iteration=1)
    seen_iterations = []

    run_config(
        CONFIG_ID,
        executor=lambda prompt, config: seen_iterations.append(config["current_iteration"])
        or "done",
        run_id="550e8400-e29b-41d4-a716-446655440006",
    )

    assert seen_iterations == [1, 2]
    assert (tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440006" / "2.json").is_file()
    assert (tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440006" / "3.json").is_file()


def test_run_uses_prompt_edits_between_iterations(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(tmp_path, max_iterations=2)
    prompts = []

    def editing_executor(prompt, config):
        prompts.append(prompt)
        if config["current_iteration"] == 0:
            external = read_json(config_path)
            external["prompt"] = "Run lint only."
            config_path.write_text(json.dumps(external), encoding="utf-8")
        return "done"

    run_config(
        CONFIG_ID,
        executor=editing_executor,
        run_id="550e8400-e29b-41d4-a716-446655440007",
    )

    second_result = read_json(
        tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440007" / "2.json"
    )

    assert prompts == ["Run tests and summarize failures.", "Run lint only."]
    assert second_result["prompt_used"] == "Run lint only."


def test_run_exits_when_paused_then_resumes_from_next_iteration_with_updated_prompt(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(
        tmp_path,
        status="paused",
        current_iteration=1,
        max_iterations=3,
        prompt="Run tests and summarize failures.",
    )
    prompts = []

    paused_summary = run_config(
        CONFIG_ID,
        executor=lambda prompt, config: prompts.append(prompt) or "should not run",
        run_id="550e8400-e29b-41d4-a716-446655440008",
    )

    resumed_config = read_json(config_path)
    resumed_config["status"] = "running"
    resumed_config["prompt"] = "Run lint only."
    config_path.write_text(json.dumps(resumed_config), encoding="utf-8")

    resumed_summary = run_config(
        CONFIG_ID,
        executor=lambda prompt, config: prompts.append(prompt) or "done",
        run_id="550e8400-e29b-41d4-a716-446655440009",
    )

    final_config = read_json(config_path)

    assert paused_summary == {
        "run_id": "550e8400-e29b-41d4-a716-446655440008",
        "status": "paused",
        "iterations_run": 0,
    }
    assert resumed_summary["status"] == "completed"
    assert prompts == ["Run lint only.", "Run lint only."]
    assert final_config["current_iteration"] == 3
    assert final_config["status"] == "completed"
    assert (
        tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440009" / "2.json"
    ).is_file()
    assert (
        tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440009" / "3.json"
    ).is_file()


@pytest.mark.parametrize("external_status", ["paused", "completed"])
def test_run_stops_when_config_is_paused_or_completed_externally(
    tmp_path, monkeypatch, external_status
):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(tmp_path, max_iterations=3)
    calls = []

    def stop_after_first_iteration(prompt, config):
        calls.append(prompt)
        external = read_json(config_path)
        external["status"] = external_status
        config_path.write_text(json.dumps(external), encoding="utf-8")
        return "Stopped by operator."

    summary = run_config(
        CONFIG_ID,
        executor=stop_after_first_iteration,
        run_id="550e8400-e29b-41d4-a716-446655440003",
    )

    config = read_json(config_path)

    assert calls == ["Run tests and summarize failures."]
    assert summary["status"] == external_status
    assert config["current_iteration"] == 1
    assert config["status"] == external_status


def test_list_configs_prints_config_names_and_statuses(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    write_config(tmp_path, id=CONFIG_ID, name="Code loop", status="pending")
    write_config(tmp_path, id=SECOND_CONFIG_ID, name="ML loop", status="paused")

    output = list_configs()

    assert "Code loop" in output
    assert "pending" in output
    assert "ML loop" in output
    assert "paused" in output


def test_status_config_prints_detail_and_run_history(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    write_config(tmp_path, name="Code loop", max_iterations=2)
    run_config(
        CONFIG_ID,
        executor=lambda prompt, config: "All tests passed.",
        run_id="550e8400-e29b-41d4-a716-446655440004",
    )

    output = status_config(CONFIG_ID)

    assert "Code loop" in output
    assert "completed" in output
    assert "2/2" in output
    assert "550e8400-e29b-41d4-a716-446655440004" in output
    assert "iteration 1: success" in output
    assert "iteration 2: success" in output


def test_run_writes_error_result_and_marks_config_failed(tmp_path, monkeypatch):
    monkeypatch.setenv("RALPH_HOME", str(tmp_path))
    config_path = write_config(tmp_path, max_iterations=3)

    def failing_executor(prompt, config):
        raise RuntimeError("Claude execution failed")

    summary = run_config(
        CONFIG_ID,
        executor=failing_executor,
        run_id="550e8400-e29b-41d4-a716-446655440005",
    )

    config = read_json(config_path)
    result = read_json(
        tmp_path / "results" / "550e8400-e29b-41d4-a716-446655440005" / "1.json"
    )

    assert summary["status"] == "failed"
    assert config["status"] == "failed"
    assert config["current_iteration"] == 1
    assert result["status"] == "error"
    assert result["result"] == "Claude execution failed"
    assert validate_result(result) == result


def test_repo_local_skill_artifact_documents_ralph_commands():
    skill_path = Path(__file__).resolve().parents[1] / "skills" / "ralph" / "SKILL.md"

    content = skill_path.read_text(encoding="utf-8")

    assert content.startswith("---\n")
    assert "name: ralph" in content
    assert "description:" in content
    assert "/ralph run <config-id>" in content
    assert "/ralph list" in content
    assert "/ralph status <config-id>" in content
