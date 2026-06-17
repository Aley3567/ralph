from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from ralph.configs import (
    ConfigCreate,
    create_config,
    delete_config,
    get_config,
    list_configs,
    update_config,
)
from ralph.database import initialize_database
from ralph.home import initialize_ralph_home
from ralph.results import list_results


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

    @app.delete("/api/configs/{config_id}", status_code=204)
    async def delete_loop_config(config_id: str):
        deleted = delete_config(app.state.ralph_home, app.state.ralph_db, config_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Config not found")

    return app


app = create_app()
