# Issue #8: 错误处理 + 生产部署模式

**Labels:** ready-for-agent, AFK

## What to build

Robust error handling across the system and a single-process production deployment mode.

Error states surfaced in the Web UI: config JSON file missing or corrupted, result file parse errors, `~/.ralph/` directory permission issues, and "no results yet" state when skill hasn't run. Each error shows a clear message with suggested action.

Production mode: FastAPI serves the built Vue3 static files from a `static/` directory, so only one process (`uvicorn`) needs to run. A `ralph build` CLI command builds the frontend and copies assets. `RALPH_HOME` environment variable is respected throughout.

## Acceptance criteria

- [ ] Missing config JSON file: API returns 404 with helpful message, UI shows "Config file not found" state
- [ ] Malformed result JSON: backend logs warning, skips file, UI shows "Parse error" indicator on affected iteration
- [ ] Permission error on `~/.ralph/`: startup check warns clearly, UI shows setup instructions
- [ ] "No results yet" empty state on Loop Detail page when no results exist
- [ ] Network error handling in frontend: retry indicator, "Server unreachable" message
- [ ] `ralph build` (or equivalent script) builds Vue frontend and copies to backend's `static/` directory
- [ ] FastAPI serves Vue SPA at `/` with history-mode routing fallback
- [ ] Single `uvicorn ralph.main:app` command starts the complete application
- [ ] `RALPH_HOME` is respected by all file operations (configs, results, schemas, templates, database)
- [ ] Tests cover error scenarios: missing files, malformed JSON, permission simulation

## Blocked by

- Issue #4 (results + polling)
