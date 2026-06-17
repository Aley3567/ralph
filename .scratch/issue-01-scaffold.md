# Issue #1: 项目脚手架 + 共享文件协议

**Labels:** ready-for-agent, AFK

## What to build

Initialize the Ralph project with a working FastAPI backend, Vue3 frontend scaffold, SQLite database, and the shared file protocol that connects Web and Claude Code.

End-to-end: the FastAPI server starts with one command (`python -m ralph` or `uvicorn`), creates `~/.ralph/` directory structure on first run (`configs/`, `results/`, `schemas/`, `templates/`), initializes SQLite at `~/.ralph/ralph.db` with tables for configs, results, and templates, and serves a minimal Vue3 page at `http://localhost:8000`. JSON Schema definitions for config and result files are in place and a shared validation library can validate both file types.

The `RALPH_HOME` environment variable overrides the default `~/.ralph/` path.

Config schema (from PRD prototype):
```json
{
  "id": "uuid",
  "name": "string",
  "prompt": "string",
  "max_iterations": "integer",
  "termination_condition": "string | null",
  "working_directory": "string",
  "status": "pending | running | paused | completed | failed",
  "current_iteration": "integer",
  "template_id": "string | null",
  "created_at": "ISO timestamp",
  "updated_at": "ISO timestamp"
}
```

Result schema (from PRD prototype):
```json
{
  "run_id": "uuid",
  "config_id": "string",
  "iteration": "integer",
  "prompt_used": "string",
  "result": "string",
  "status": "success | error",
  "started_at": "ISO timestamp",
  "completed_at": "ISO timestamp",
  "metadata": "object"
}
```

## Acceptance criteria

- [ ] `pip install -e .` (or equivalent) installs the backend with all dependencies
- [ ] `npm install` in the frontend directory installs Vue3 dependencies
- [ ] Running the FastAPI server creates `~/.ralph/` with `configs/`, `results/`, `schemas/`, `templates/` subdirectories
- [ ] SQLite database is created at `~/.ralph/ralph.db` with `configs`, `results`, `templates` tables
- [ ] JSON Schema files exist and can validate a well-formed config and result JSON
- [ ] Malformed JSON (missing fields, wrong types, invalid status) is rejected by the validation library
- [ ] `RALPH_HOME=/tmp/test-ralph` overrides the default directory
- [ ] FastAPI serves a minimal Vue3 page at `/`
- [ ] `pytest` passes with tests covering schema validation (valid + invalid cases) and database initialization

## Blocked by

None - can start immediately
