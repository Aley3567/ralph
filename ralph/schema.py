import json
from importlib import resources
from typing import Any, Dict

from jsonschema import Draft202012Validator, FormatChecker, ValidationError


Payload = Dict[str, Any]


class SchemaValidationError(ValueError):
    """Raised when a shared protocol payload fails JSON Schema validation."""


def validate_config(payload: Payload) -> Payload:
    return _validate("config.schema.json", payload)


def validate_result(payload: Payload) -> Payload:
    return _validate("result.schema.json", payload)


def _validate(schema_name: str, payload: Payload) -> Payload:
    schema = _load_schema(schema_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    try:
        validator.validate(payload)
    except ValidationError as exc:
        path = ".".join(str(part) for part in exc.absolute_path)
        location = f" at {path}" if path else ""
        raise SchemaValidationError(f"Invalid {schema_name}{location}: {exc.message}") from exc
    return payload


def _load_schema(schema_name: str) -> Payload:
    schema_path = resources.files("ralph.schemas").joinpath(schema_name)
    return json.loads(schema_path.read_text(encoding="utf-8"))
