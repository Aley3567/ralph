# Issue #2: 创建循环配置（全链路）

**Labels:** ready-for-agent, AFK

## What to build

A complete vertical slice for creating and viewing loop configurations: Web form → API → SQLite + JSON file → Dashboard list.

The user fills out a form with prompt content, max iteration count (or termination condition), and working directory. Submitting the form calls a FastAPI endpoint that writes the config to both SQLite and `~/.ralph/configs/{id}.json`. The Dashboard page lists all configured loops with name, status, iteration count, and working directory.

The config editor supports editing an existing config (same form, pre-filled). Deleting a config removes it from SQLite and deletes the JSON file.

## Acceptance criteria

- [ ] Config Editor page: form with fields for name, prompt (textarea), max_iterations, termination_condition, working_directory
- [ ] POST `/api/configs` creates a new config in SQLite and writes `~/.ralph/configs/{id}.json`
- [ ] GET `/api/configs` returns all configs
- [ ] GET `/api/configs/{id}` returns a single config
- [ ] PUT `/api/configs/{id}` updates both SQLite and the JSON file
- [ ] DELETE `/api/configs/{id}` removes from SQLite and deletes the JSON file
- [ ] Dashboard page lists all configs with name, status badge, iteration count, working directory
- [ ] The JSON file written to disk passes schema validation
- [ ] API tests cover CRUD operations, validation errors (missing prompt, invalid directory), and 404 cases

## Blocked by

- Issue #1 (scaffold + file protocol)
