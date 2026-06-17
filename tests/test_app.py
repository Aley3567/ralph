from fastapi.testclient import TestClient

from ralph.app import create_app


def test_root_serves_vue_entry_and_initializes_storage(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert 'id="app"' in response.text
    assert "Claude loop dashboard" in response.text
    assert "/src/main.ts" not in response.text
    assert (home / "configs").is_dir()
    assert (home / "results").is_dir()
    assert (home / "schemas").is_dir()
    assert (home / "templates").is_dir()
    assert (home / "ralph.db").is_file()
