from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from ralph.configs import (
    ConfigCreate,
    ConfigStatusUpdate,
    create_config,
    create_config_from_template,
    delete_config,
    get_config,
    list_configs,
    update_config,
    update_config_status,
)
from ralph.database import initialize_database
from ralph.home import initialize_ralph_home
from ralph.results import list_results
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


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        home = initialize_ralph_home()
        app.state.ralph_home = home
        app.state.ralph_db = initialize_database(home)
        initialize_templates(home, app.state.ralph_db)
        yield

    app = FastAPI(title="Ralph", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def root() -> str:
        return INDEX_HTML

    @app.post("/api/configs", status_code=201)
    async def create_loop_config(request: ConfigCreate):
        return create_config(app.state.ralph_home, app.state.ralph_db, request)

    @app.get("/api/configs")
    async def list_loop_configs():
        return list_configs(app.state.ralph_db)

    @app.get("/api/templates")
    async def list_loop_templates():
        return list_templates(app.state.ralph_db)

    @app.post("/api/templates", status_code=201)
    async def create_loop_template(request: TemplateCreate):
        template = create_template_from_config(
            app.state.ralph_home, app.state.ralph_db, request
        )
        if template is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return template

    @app.put("/api/templates/{template_id}")
    async def update_loop_template(template_id: str, request: TemplateUpdate):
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
        template = clone_template(app.state.ralph_home, app.state.ralph_db, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return template

    @app.post("/api/configs/from-template/{template_id}", status_code=201)
    async def create_loop_config_from_template(template_id: str):
        template = get_template(app.state.ralph_db, template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return create_config_from_template(
            app.state.ralph_home, app.state.ralph_db, template
        )

    @app.get("/api/configs/{config_id}")
    async def get_loop_config(config_id: str):
        config = get_config(app.state.ralph_db, config_id)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return config

    @app.get("/api/configs/{config_id}/results")
    async def list_loop_results(config_id: str, since: Optional[str] = None):
        config = get_config(app.state.ralph_db, config_id)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return list_results(app.state.ralph_home, app.state.ralph_db, config_id, since)

    @app.put("/api/configs/{config_id}")
    async def update_loop_config(config_id: str, request: ConfigCreate):
        config = update_config(app.state.ralph_home, app.state.ralph_db, config_id, request)
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return config

    @app.patch("/api/configs/{config_id}/status")
    async def update_loop_config_status(config_id: str, request: ConfigStatusUpdate):
        config = update_config_status(
            app.state.ralph_home, app.state.ralph_db, config_id, request
        )
        if config is None:
            raise HTTPException(status_code=404, detail="Config not found")
        return config

    @app.delete("/api/configs/{config_id}", status_code=204)
    async def delete_loop_config(config_id: str):
        deleted = delete_config(app.state.ralph_home, app.state.ralph_db, config_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Config not found")

    return app


app = create_app()
