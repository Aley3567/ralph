import os
import shutil
from importlib import resources
from pathlib import Path


PROTOCOL_DIRECTORIES = ("configs", "results", "schemas", "templates")


def ralph_home() -> Path:
    configured = os.environ.get("RALPH_HOME")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".ralph"


def initialize_ralph_home() -> Path:
    home = ralph_home()
    home.mkdir(parents=True, exist_ok=True)

    for directory in PROTOCOL_DIRECTORIES:
        protocol_dir = home / directory
        protocol_dir.mkdir(parents=True, exist_ok=True)
        _ensure_writable(protocol_dir)

    _copy_schema_files(home / "schemas")
    return home


def _copy_schema_files(target_dir: Path) -> None:
    schema_package = resources.files("ralph.schemas")
    for schema_file in schema_package.iterdir():
        if schema_file.name.endswith(".schema.json"):
            with resources.as_file(schema_file) as source:
                shutil.copyfile(source, target_dir / schema_file.name)


def _ensure_writable(path: Path) -> None:
    probe = path / ".ralph-write-test"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
