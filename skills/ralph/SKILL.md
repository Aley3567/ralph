---
name: ralph
description: Execute Ralph loop configs through the shared file protocol.
---

# Ralph Skill

Use this skill when the user invokes `/ralph run <config-id>`, `/ralph list`, or
`/ralph status <config-id>` inside Claude Code.

Ralph uses a shared local file protocol. Resolve the Ralph home directory from
`RALPH_HOME`; if it is unset, use `~/.ralph`.

## Commands

### `/ralph run <config-id>`

1. Read and validate `configs/<config-id>.json` from Ralph home.
2. If the config status is `paused` or `completed`, report that no execution was
   started.
3. Create a new UUID `run_id`.
4. Set the config status to `running` and update `updated_at`.
5. While `current_iteration` is less than `max_iterations`:
   - Re-read the config before each iteration so Web-side edits are observed.
   - Stop before executing if the status is `paused` or `completed`.
   - Execute the current `prompt` in the config's `working_directory`.
   - Write the result to `results/<run_id>/<iteration>.json`.
   - Increment `current_iteration` in the config.
   - If execution failed, write an error result and set config status to
     `failed`.
   - If `max_iterations` has been reached, set config status to `completed`.
   - Otherwise keep status `running` and continue.

Each result file must match `schemas/result.schema.json` and include:
`run_id`, `config_id`, `iteration`, `prompt_used`, `result`, `status`,
`started_at`, `completed_at`, and `metadata`.

### `/ralph list`

Read all JSON files in `configs/` and print each loop's name, status,
`current_iteration`, `max_iterations`, and id.

### `/ralph status <config-id>`

Read `configs/<config-id>.json` and print its name, status, current iteration,
max iterations, working directory, and matching result files found under
`results/*/*.json`.

## Local Development

This repository keeps the installable skill artifact at `skills/ralph/SKILL.md`.
To install it later, copy that directory to `~/.claude/skills/ralph/`. Do not
write to the real Claude skills directory during tests.

The repo-local implementation is `ralph.skill_runner.run_config(config_id,
executor=...)`. The executor is intentionally injected by the Claude Code skill
host so tests can use fakes and the Python runner never calls Claude directly.
