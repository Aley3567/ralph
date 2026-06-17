import json
from contextlib import asynccontextmanager
from json import JSONDecodeError
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from ralph.configs import (
    ConfigCreate,
    create_config,
    create_config_from_template,
    delete_config,
    get_config,
    list_configs,
    update_config,
)
from ralph.database import initialize_database
from ralph.home import initialize_ralph_home, ralph_home
from ralph.results import list_results
from ralph.schema import SchemaValidationError, validate_config
from ralph.template_service import (
    PresetTemplateError,
    TemplateUpdate,
    clone_template,
    delete_template,
    get_template,
    initialize_templates,
    list_templates,
    update_template,
)
from ralph.template_service import TemplateCreate, create_template_from_config


DEFAULT_STATIC_DIR = Path(__file__).with_name("static")

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Ralph</title>
    <style>
      body {
        min-height: 100vh;
        display: grid;
        place-items: center;
        margin: 0;
        font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        color: #172026;
        background: #f6f7f4;
      }

      main {
        width: min(560px, calc(100vw - 32px));
        border: 1px solid #d7ddd2;
        border-radius: 8px;
        padding: 32px;
        background: #ffffff;
      }

      p:first-child {
        margin: 0 0 8px;
        font-size: 0.82rem;
        font-weight: 700;
        text-transform: uppercase;
        color: #396b53;
      }

      h1 {
        margin: 0;
        font-size: 2rem;
        line-height: 1.15;
      }

      p:last-child {
        margin: 12px 0 0;
        color: #4c5961;
      }
    </style>
  </head>
  <body>
    <main id="app">
      <p>Ralph</p>
      <h1>Claude loop dashboard</h1>
      <p>Shared files and local storage are ready.</p>
    </main>
  </body>
</html>
"""


def create_app(static_dir: Optional[Path] = None) -> FastAPI:
    resolved_static_dir = static_dir or DEFAULT_STATIC_DIR
    index_path = resolved_static_dir / "index.html"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ralph_startup_error = None
        try:
            home = initialize_ralph_home()
            app.state.ralph_home = home
            app.state.ralph_db = initialize_database(home)
            initialize_templates(home, app.state.ralph_db)
        except OSError:
            home = ralph_home()
            app.state.ralph_home = home
            app.state.ralph_db = None
            app.state.ralph_startup_error = {
                "ok": False,
                "code": "ralph_home_unavailable",
                "message": f"Ralph home is not writable: {home}",
                "action": "Check RALPH_HOME permissions or set RALPH_HOME to a writable directory.",
            }
        yield

    app = FastAPI(title="Ralph", lifespan=lifespan)

    assets_dir = resolved_static_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    def require_ready() -> None:
        if app.state.ralph_startup_error is not None:
            raise HTTPException(status_code=503, detail=app.state.ralph_startup_error)

    def config_file_not_found() -> HTTPException:
        return HTTPException(
            status_code=404,
            detail={
                "code": "config_file_not_found",
                "message": "Config file not found.",
                "action": "Recreate the loop config or restore the missing JSON file.",
            },
        )

    def config_file_malformed() -> HTTPException:
        return HTTPException(
            status_code=422,
            detail={
                "code": "config_file_malformed",
                "message": "Config file is malformed.",
                "action": "Fix the JSON syntax or recreate the loop config from the dashboard.",
            },
        )

    def require_config_file(config_id: str) -> None:
        config_path = app.state.ralph_home / "configs" / f"{config_id}.json"
        if not config_path.is_file():
            raise config_file_not_found()
        try:
            validate_config(json.loads(config_path.read_text(encoding="utf-8")))
        except (JSONDecodeError, OSError, SchemaValidationError):
            raise config_file_malformed()

    async def spa_index():
        if index_path.is_file():
            return FileResponse(index_path)
        return HTMLResponse(INDEX_HTML)

    @app.get("/")
    async def root():
        return await spa_index()

    @app.get("/api/system/status")
    async def system_status():
        if app.state.ralph_startup_error is not None:
            return app.state.ralph_startup_error
        return {"ok": True, "code": "ready", "message": "Ralph is ready.", "action": None}

    @app.post("/api/configs", status_code=201)
    async def create_loop_config(request: ConfigCreate):
        require_ready()
        return create_config(app.state.ralph_home, app.state.ralph_db, request)

    @app.get("/api/configs")
    async def list_loop_configs():
        require_ready()
        return list_configs(app.state.ralph_db)

    @app.get("/api/templates")
    async def list_loop_templates():
        require_ready()
        return list_templates(app.state.ralph_db)

    @app.post("/api/templates", status_code=201)
    async def create_loop_template(request: TemplateCreate):
        require_ready()
        template = create_template_from_config(
            app.state.ralph_home, app.state.ralph_db, request
        )
        if template is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return template

    @app.put("/api/templates/{template_id}")
    async def update_loop_template(template_id: str, request: TemplateUpdate):
        require_ready()
        try:
            template = update_template(
                app.state.ralph_home, app.state.ralph_db, template_id, request
            )
        except PresetTemplateError:
            raise HTTPException(status_code=403, detail="Preset templates are read-only")
        if template is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return template

    @app.delete("/api/templates/{template_id}", status_code=204)
    async def delete_loop_template(template_id: str):
        require_ready()
        try:
            deleted = delete_template(
                app.state.ralph_home, app.state.ralph_db, template_id
            )
        except PresetTemplateError:
            raise HTTPException(status_code=403, detail="Preset templates are read-only")
        if not deleted:
            raise HTTPException(status_code=404, detail="Template not found")

    @app.post("/api/templates/{template_id}/clone", status_code=201)
    async def clone_loop_template(template_id: str):
        require_ready()
        template = clone_template(app.state.ralph_home, app.state.ralph_db, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return template

    @app.post("/api/configs/from-template/{template_id}", status_code=201)
    async def create_loop_config_from_template(template_id: str):
        require_ready()
        template = get_template(app.state.ralph_db, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return create_config_from_template(
            app.state.ralph_home, app.state.ralph_db, template
        )

    @app.get("/api/configs/{config_id}")
    async def get_loop_config(config_id: str):
        require_ready()
        config = get_config(app.state.ralph_db, config_id)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        require_config_file(config_id)
        return config

    @app.get("/api/configs/{config_id}/results")
    async def list_loop_results(config_id: str, since: Optional[str] = None):
        require_ready()
        config = get_config(app.state.ralph_db, config_id)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        require_config_file(config_id)
        return list_results(app.state.ralph_home, app.state.ralph_db, config_id, since)

    @app.put("/api/configs/{config_id}")
    async def update_loop_config(config_id: str, request: ConfigCreate):
        require_ready()
        config = update_config(app.state.ralph_home, app.state.ralph_db, config_id, request)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return config

    @app.delete("/api/configs/{config_id}", status_code=204)
    async def delete_loop_config(config_id: str):
        require_ready()
        deleted = delete_config(app.state.ralph_home, app.state.ralph_db, config_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Config not found")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        return await spa_index()

    return app


app = create_app()
