# Issue #5: 人机协作 — 暂停/修改/继续

**Labels:** ready-for-agent, AFK

## What to build

The core human-in-the-loop interaction: pause a running loop from the Web UI, edit the prompt or parameters, then resume — with the Claude Code skill respecting these mid-flight changes.

On the Loop Detail page, a "Pause" button sets the config's `status` to `paused` (written to both SQLite and the JSON file). While paused, the user can edit the prompt or other parameters through an inline editor. A "Resume" button sets status back to `running`. The Claude Code skill checks the config file at the start of each iteration and picks up any changes to prompt, max_iterations, or termination_condition.

## Acceptance criteria

- [ ] "Pause" button on Loop Detail page writes `status: "paused"` to config JSON and SQLite
- [ ] "Resume" button writes `status: "running"` to config JSON and SQLite
- [ ] While paused, prompt textarea is editable inline on the Loop Detail page
- [ ] Edited prompt is persisted to both SQLite and config JSON on save
- [ ] Claude Code skill detects `status: "paused"` and stops iterating (waits or exits gracefully)
- [ ] After resume, skill continues from `current_iteration + 1` with the updated prompt
- [ ] UI shows clear visual state for paused vs running vs completed
- [ ] "Stop" button sets `status: "completed"` to permanently end the loop
- [ ] Tests cover the pause → edit → resume cycle through the API layer

## Blocked by

- Issue #4 (results + polling)
