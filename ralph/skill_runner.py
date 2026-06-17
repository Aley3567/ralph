import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional
from uuid import uuid4

from ralph.home import initialize_ralph_home
from ralph.schema import Payload, validate_config, validate_result


Executor = Callable[[str, Payload], str]


class SkillRunnerError(RuntimeError):
    """Raised when the skill runner cannot complete a requested command."""


def run_config(
    config_id: str,
    *,
    executor: Executor,
    run_id: Optional[str] = None,
    home: Optional[Path] = None,
) -> Payload:
    ralph_home = initialize_ralph_home() if home is None else home
    config_path = ralph_home / "configs" / f"{config_id}.json"
    config = _read_config(config_path)
    run_id = run_id or str(uuid4())
    iterations_run = 0

    if config["status"] in {"paused", "completed"}:
        return {"run_id": run_id, "status": config["status"], "iterations_run": 0}

    config["status"] = "running"
    config["updated_at"] = _now()
    _write_config(config_path, config)

    while config["current_iteration"] < config["max_iterations"]:
        if config["status"] in {"paused", "completed"}:
            break

        iteration = config["current_iteration"] + 1
        started_at = _now()
        try:
            output = executor(config["prompt"], dict(config))
            result_status = "success"
            failed = False
        except Exception as exc:  # pragma: no cover - exact exception type is caller-owned
            output = str(exc)
            result_status = "error"
            failed = True

        completed_at = _now()
        result = {
            "run_id": run_id,
            "config_id": config["id"],
            "iteration": iteration,
            "prompt_used": config["prompt"],
            "result": output,
            "status": result_status,
            "started_at": started_at,
            "completed_at": completed_at,
            "metadata": {},
        }
        _write_result(ralph_home, run_id, iteration, result)
        iterations_run += 1

        latest = _read_config(config_path)
        latest["current_iteration"] = iteration
        latest["updated_at"] = _now()

        if failed:
            latest["status"] = "failed"
            _write_config(config_path, latest)
            return {"run_id": run_id, "status": "failed", "iterations_run": iterations_run}

        if latest["status"] in {"paused", "completed"}:
            _write_config(config_path, latest)
            return {"run_id": run_id, "status": latest["status"], "iterations_run": iterations_run}

        if iteration >= latest["max_iterations"]:
            latest["status"] = "completed"
            _write_config(config_path, latest)
            return {"run_id": run_id, "status": "completed", "iterations_run": iterations_run}

        latest["status"] = "running"
        _write_config(config_path, latest)
        config = latest

    return {"run_id": run_id, "status": config["status"], "iterations_run": iterations_run}


def list_configs(*, home: Optional[Path] = None) -> str:
    ralph_home = initialize_ralph_home() if home is None else home
    config_dir = ralph_home / "configs"
    configs = [_read_config(path) for path in sorted(config_dir.glob("*.json"))]
    if not configs:
        return "No Ralph configs found."

    lines = ["Ralph configs:"]
    for config in configs:
        lines.append(
            f"- {config['name']} [{config['status']}] "
            f"{config['current_iteration']}/{config['max_iterations']} ({config['id']})"
        )
    return "\n".join(lines)


def status_config(config_id: str, *, home: Optional[Path] = None) -> str:
    ralph_home = initialize_ralph_home() if home is None else home
    config = _read_config(ralph_home / "configs" / f"{config_id}.json")
    lines = [
        f"{config['name']} [{config['status']}]",
        f"id: {config['id']}",
        f"iteration: {config['current_iteration']}/{config['max_iterations']}",
        f"working_directory: {config['working_directory']}",
    ]

    results = _read_results_for_config(ralph_home, config_id)
    if results:
        lines.append("run history:")
        for result in results:
            lines.append(
                f"- {result['run_id']} iteration {result['iteration']}: {result['status']}"
            )
    else:
        lines.append("run history: none")

    return "\n".join(lines)


def _read_config(config_path: Path) -> Payload:
    if not config_path.is_file():
        raise SkillRunnerError(f"Config not found: {config_path}")
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    return validate_config(payload)


def _read_results_for_config(ralph_home: Path, config_id: str) -> List[Payload]:
    results = []
    for result_path in sorted((ralph_home / "results").glob("*/*.json")):
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        result = validate_result(payload)
        if result["config_id"] == config_id:
            results.append(result)
    return sorted(results, key=lambda item: (item["run_id"], item["iteration"]))


def _write_config(config_path: Path, payload: Payload) -> None:
    validate_config(payload)
    config_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _write_result(ralph_home: Path, run_id: str, iteration: int, payload: Payload) -> None:
    validate_result(payload)
    result_dir = ralph_home / "results" / run_id
    result_dir.mkdir(parents=True, exist_ok=True)
    result_path = result_dir / f"{iteration}.json"
    result_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
