# PRD: Ralph — 可视化 Claude 自动化循环管理器

## Problem Statement

Claude Code 内置的 `/loop` 和 `CronCreate` 能力只能通过命令行配置，每次修改循环逻辑需要手动编辑 prompt 或重新输入参数。用户无法直观看到循环执行的历史、状态和结果，也无法根据上一轮的结果灵活调整下一轮的行为方向。对于需要反复迭代的任务（代码巡检、ML 实验、通用自动化），这种纯终端交互方式效率低、可追溯性差。

## Solution

Ralph 是一个本地 Web 仪表盘，提供可视化界面来配置、管理和监控 Claude Code 自动化任务循环。用户在浏览器中设置循环参数（prompt、次数、工作目录），系统通过共享 JSON 文件与 Claude Code skill 通信：Web 端写配置文件，用户在 Claude Code 中执行 `/ralph run` 读取配置并执行，执行结果写回文件后由 Web 端轮询展示。支持人机协作模式——Claude 每轮执行后将结果汇报到仪表盘，用户查看后决定下一步方向。

## User Stories

1. As a developer, I want to create a new loop configuration through a web form, so that I don't have to manually write JSON config files.
2. As a developer, I want to specify a prompt, iteration count, and working directory for each loop, so that the loop executes exactly what I need in the right context.
3. As a developer, I want to set a termination condition (max iterations or custom stop criteria), so that loops don't run indefinitely.
4. As a developer, I want to see a list of all my configured loops on a dashboard, so that I can manage multiple automation tasks at a glance.
5. As a developer, I want to start a loop by running `/ralph run` in Claude Code, so that execution stays within Claude Code's tool ecosystem.
6. As a developer, I want Claude Code to read the loop configuration from a shared JSON file, so that the Web UI and Claude Code stay decoupled.
7. As a developer, I want Claude to write execution results back to a shared result file, so that the Web dashboard can display them.
8. As a developer, I want to see each iteration's result on the Web dashboard as it completes, so that I can monitor progress in near-real-time.
9. As a developer, I want to view the full execution history of a loop (all past runs and their iterations), so that I can track patterns and regressions.
10. As a developer, I want to pause or stop a running loop from the Web UI by updating the config file, so that Claude Code picks up the stop signal on the next iteration.
11. As a developer, I want to edit a loop's prompt between iterations, so that I can steer Claude's behavior based on intermediate results.
12. As a developer, I want to select from preset templates (code quality check, ML experiment iteration), so that I can quickly set up common loop patterns.
13. As a developer, I want to save my custom loop configuration as a reusable template, so that I don't have to reconfigure from scratch each time.
14. As a developer, I want to clone an existing template and modify it, so that I can create variations of common patterns.
15. As a developer, I want to delete templates I no longer need, so that the template list stays clean.
16. As a developer, I want to see a summary/statistics view of a loop run (total iterations, success/fail count, duration), so that I can evaluate loop effectiveness.
17. As a developer, I want to filter and search my loop history by date, status, or template type, so that I can find specific past runs.
18. As a developer, I want the Web dashboard to auto-refresh or poll for new results, so that I see updates without manually reloading.
19. As a developer, I want to see which loop is currently active and its progress (iteration N of M), so that I know what's running.
20. As a developer, I want to export a loop's results as JSON or Markdown, so that I can share findings or archive them.
21. As a developer, I want the shared config and result files to use a well-defined JSON schema, so that both Web and Claude Code can validate data integrity.
22. As a developer, I want error states (Claude Code not running, file permission issues, malformed JSON) to be surfaced clearly in the Web UI, so that I can diagnose problems quickly.
23. As a developer, I want the FastAPI server to start with a single command, so that setup is minimal.
24. As a developer, I want the Vue3 frontend to be served by the FastAPI backend in production mode, so that I only need to run one process.

## Implementation Decisions

### Architecture: Shared File Protocol

The system uses a file-based communication protocol between the Web application and Claude Code:

- **Config directory**: `~/.ralph/configs/` — one JSON file per loop configuration
- **Result directory**: `~/.ralph/results/` — one JSON file per iteration result, organized by run ID
- **Schema directory**: `~/.ralph/schemas/` — JSON Schema files for validation

The Web backend (FastAPI) writes config files and reads result files. The Claude Code skill reads config files and writes result files. This keeps the two systems fully decoupled — neither depends on the other being running.

### Config File Schema (decision)

```json
{
  "id": "uuid",
  "name": "loop display name",
  "prompt": "the prompt Claude will execute each iteration",
  "max_iterations": 10,
  "termination_condition": "optional natural language stop condition",
  "working_directory": "/absolute/path",
  "status": "pending | running | paused | completed | failed",
  "current_iteration": 0,
  "template_id": "optional template reference",
  "created_at": "ISO timestamp",
  "updated_at": "ISO timestamp"
}
```

### Result File Schema (decision)

```json
{
  "run_id": "uuid",
  "config_id": "references config.id",
  "iteration": 1,
  "prompt_used": "actual prompt sent",
  "result": "Claude's response text",
  "status": "success | error",
  "started_at": "ISO timestamp",
  "completed_at": "ISO timestamp",
  "metadata": {}
}
```

### Data Flow

1. User creates/edits loop config via Web UI → FastAPI writes to `~/.ralph/configs/{id}.json` and records in SQLite
2. User runs `/ralph run [config-id]` in Claude Code → skill reads config JSON, executes prompt in a loop
3. Each iteration → skill writes result JSON to `~/.ralph/results/{run_id}/{iteration}.json`
4. Web backend polls `~/.ralph/results/` directory → ingests new result files into SQLite → serves to frontend via API
5. User views results on dashboard, optionally edits config for next iteration → back to step 1

### Template System

- Preset templates are bundled as JSON files in the application's `templates/` directory
- User-created templates are stored in `~/.ralph/templates/` and in SQLite
- A template is simply a config file with `is_template: true` and no runtime state fields

### Frontend Architecture

- Vue3 with Composition API
- Component library: to be decided at implementation time (Naive UI or Element Plus)
- Pages: Dashboard (loop list + status), Loop Detail (iteration history + results), Config Editor (form), Templates (browse + create)
- State management: Pinia
- Polling interval for result updates: 3 seconds

### Backend Architecture

- FastAPI with async endpoints
- SQLite via `aiosqlite` for async database access
- File watcher or periodic scan for new result files
- Single `uvicorn` process serves both API and static frontend assets in production

### Claude Code Skill (`/ralph`)

- Registered as a Claude Code skill in `~/.claude/skills/ralph/`
- Subcommands: `run [config-id]`, `list`, `status`
- Reads config from `~/.ralph/configs/`, writes results to `~/.ralph/results/`
- Respects `status` field — stops if set to `paused` or `completed`
- Human-in-the-loop: after each iteration, writes result and checks config for updated instructions before proceeding

## Testing Decisions

Tests should verify external behavior through the system's natural interfaces, not internal implementation details. A good test exercises a complete data path through a seam.

### Seam 1: Shared File Protocol

- Write a config JSON from the "Web side", read and validate it from the "Claude Code side"
- Write a result JSON from the "Claude Code side", read and validate it from the "Web side"
- Test schema validation: malformed JSON, missing required fields, invalid status values
- Test concurrent access: Web writes config while Claude Code reads it

### Seam 2: FastAPI API

- CRUD operations on loop configurations via HTTP
- Query execution history with filters (date, status, template)
- Template CRUD operations
- Error responses for invalid inputs
- Polling endpoint returns new results since last check

### Seam 3: SQLite Data Layer

- Database initialization and migration
- CRUD for configs, results, templates
- Query performance with realistic data volumes
- Data integrity constraints

### Seam 4: Template System

- Load preset templates from bundled directory
- Save user config as template
- Instantiate a new config from a template
- Delete user templates (preset templates are read-only)

### Prior Art

This is a greenfield project. Test patterns should follow FastAPI's `TestClient` for API tests and standard `pytest` fixtures for data layer tests. Vue frontend tests using Vitest + Vue Test Utils for component tests.

## Out of Scope

- **Automatic triggering**: No file watcher or webhook to auto-start Claude Code execution. The user manually runs `/ralph run`.
- **Multi-user support**: This is a single-user local tool. No authentication, no user management.
- **Remote deployment**: Runs on localhost only. No Docker, no cloud deployment.
- **Advanced scheduling**: No cron-like scheduling in the Web UI. Use Claude Code's built-in `CronCreate` for that.
- **Claude API direct integration**: The Web backend does not call the Anthropic API directly. All Claude interaction goes through Claude Code's skill system.
- **Real-time WebSocket**: MVP uses polling. WebSocket upgrade is a future iteration.
- **Notification system**: No push notifications, desktop alerts, or email. User checks the dashboard.
- **Version control integration**: No Git operations from within Ralph.
- **Collaborative editing**: Single-user, single-session only.

## Further Notes

- The `~/.ralph/` directory is the single source of truth for the file protocol. Both the Web app and Claude Code skill must agree on this path. It should be configurable via environment variable (`RALPH_HOME`).
- The Claude Code skill should be installable by copying files to `~/.claude/skills/ralph/`. No package manager needed.
- SQLite database lives at `~/.ralph/ralph.db`. The Web backend creates it on first run with all necessary tables.
- Preset templates should cover at least: (1) Code Quality Check — runs lint, test, security scan; (2) ML Experiment Loop — runs training, logs metrics, suggests parameter changes; (3) Generic Automation — blank template with just prompt and iteration count.
- The polling approach means results appear with up to 3-second delay. This is acceptable for MVP given the typical loop iteration duration (seconds to minutes).
- Future iterations could add: WebSocket for real-time updates, diff view between iterations, chart visualization for ML metrics, conditional branching logic in loop configs.
