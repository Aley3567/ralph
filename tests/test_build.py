from pathlib import Path

import ralph.__main__ as cli


def test_build_frontend_runs_npm_and_copies_dist(tmp_path, monkeypatch):
    frontend_dir = tmp_path / "frontend"
    dist_dir = frontend_dir / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text('<div id="app"></div>', encoding="utf-8")
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir()
    (assets_dir / "app.js").write_text("console.log('ralph')", encoding="utf-8")
    static_dir = tmp_path / "ralph" / "static"
    calls = []

    def fake_run(command, cwd, check):
        calls.append((command, Path(cwd), check))

    monkeypatch.setattr(cli.subprocess, "run", fake_run)

    cli.build_frontend(frontend_dir=frontend_dir, static_dir=static_dir)

    assert calls == [(["npm", "run", "build"], frontend_dir, True)]
    assert (static_dir / "index.html").read_text(encoding="utf-8") == '<div id="app"></div>'
    assert (static_dir / "assets" / "app.js").read_text(encoding="utf-8") == "console.log('ralph')"
