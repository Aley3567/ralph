from fastapi.testclient import TestClient

import ralph.app as app_module
from ralph.app import create_app


def test_root_serves_vue_entry_and_initializes_storage(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app(static_dir=tmp_path / "missing-static")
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


def test_startup_permission_error_is_reported_by_system_status(tmp_path, monkeypatch):
    home = tmp_path / "blocked-home"
    monkeypatch.setenv("RALPH_HOME", str(home))

    def raise_permission_error():
        raise PermissionError(f"Permission denied: {home}")

    monkeypatch.setattr(app_module, "initialize_ralph_home", raise_permission_error)

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/system/status")

    assert response.status_code == 200
    assert response.json() == {
        "ok": False,
        "code": "ralph_home_unavailable",
        "message": f"Ralph home is not writable: {home}",
        "action": "Check RALPH_HOME permissions or set RALPH_HOME to a writable directory.",
    }


def test_spa_fallback_serves_built_index_and_static_assets(tmp_path, monkeypatch):
    home = tmp_path / "ralph-home"
    static_dir = tmp_path / "static"
    assets_dir = static_dir / "assets"
    assets_dir.mkdir(parents=True)
    (static_dir / "index.html").write_text(
        '<div id="app"></div><script src="/assets/app.js"></script>',
        encoding="utf-8",
    )
    (assets_dir / "app.js").write_text("console.log('ralph')", encoding="utf-8")
    monkeypatch.setenv("RALPH_HOME", str(home))

    app = create_app(static_dir=static_dir)
    with TestClient(app) as client:
        root = client.get("/")
        nested = client.get("/loops/config-1")
        asset = client.get("/assets/app.js")
        api_404 = client.get("/api/missing")

    assert root.status_code == 200
    assert '<div id="app"></div>' in root.text
    assert nested.status_code == 200
    assert nested.text == root.text
    assert asset.status_code == 200
    assert "console.log('ralph')" in asset.text
    assert api_404.status_code == 404
