from pathlib import Path

from ralph.home import initialize_ralph_home


def test_initialize_ralph_home_uses_env_override_and_creates_protocol_dirs(tmp_path, monkeypatch):
    custom_home = tmp_path / "test-ralph"
    monkeypatch.setenv("RALPH_HOME", str(custom_home))

    home = initialize_ralph_home()

    assert home == custom_home
    assert (home / "configs").is_dir()
    assert (home / "results").is_dir()
    assert (home / "schemas").is_dir()
    assert (home / "templates").is_dir()
    assert (home / "schemas" / "config.schema.json").is_file()
    assert (home / "schemas" / "result.schema.json").is_file()
    assert not (Path.home() / ".ralph" / "test-ralph").exists()
