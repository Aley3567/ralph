import pytest

from ralph.schema import SchemaValidationError, validate_config, validate_result


def valid_config():
    return {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "name": "Code quality loop",
        "prompt": "Run tests and summarize failures.",
        "max_iterations": 3,
        "termination_condition": None,
        "working_directory": "/tmp/project",
        "status": "pending",
        "current_iteration": 0,
        "template_id": None,
        "created_at": "2026-06-17T09:00:00Z",
        "updated_at": "2026-06-17T09:00:00Z",
    }


def valid_result():
    return {
        "run_id": "550e8400-e29b-41d4-a716-446655440001",
        "config_id": "550e8400-e29b-41d4-a716-446655440000",
        "iteration": 1,
        "prompt_used": "Run tests and summarize failures.",
        "result": "All tests passed.",
        "status": "success",
        "started_at": "2026-06-17T09:00:00Z",
        "completed_at": "2026-06-17T09:01:00Z",
        "metadata": {},
    }


def test_valid_shared_file_payloads_pass_schema_validation():
    assert validate_config(valid_config()) == valid_config()
    assert validate_result(valid_result()) == valid_result()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload.pop("prompt"),
        lambda payload: payload.__setitem__("max_iterations", "3"),
        lambda payload: payload.__setitem__("status", "unknown"),
    ],
)
def test_invalid_config_payloads_are_rejected(mutate):
    payload = valid_config()
    mutate(payload)

    with pytest.raises(SchemaValidationError):
        validate_config(payload)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload.pop("result"),
        lambda payload: payload.__setitem__("iteration", "1"),
        lambda payload: payload.__setitem__("status", "pending"),
    ],
)
def test_invalid_result_payloads_are_rejected(mutate):
    payload = valid_result()
    mutate(payload)

    with pytest.raises(SchemaValidationError):
        validate_result(payload)
