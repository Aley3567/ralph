# Issue #3: Claude Code skill 执行循环

**Labels:** ready-for-agent, AFK

## What to build

A Claude Code skill registered at `~/.claude/skills/ralph/` that reads a loop config and executes it iteratively, writing results back through the shared file protocol.

`/ralph run [config-id]` reads `~/.ralph/configs/{id}.json`, updates status to `running`, then loops: execute the prompt, write iteration result to `~/.ralph/results/{run_id}/{iteration}.json`, increment `current_iteration` in the config file, check if `max_iterations` reached or `status` changed (paused/completed) before continuing.

`/ralph list` shows all configs with their current status. `/ralph status [config-id]` shows detail for one config.

The skill writes a `run_id` (UUID) at the start of each run. Each iteration result includes the prompt used, Claude's response, timing, and success/error status.

## Acceptance criteria

- [ ] Skill file at `~/.claude/skills/ralph/SKILL.md` with correct frontmatter
- [ ] `/ralph run <id>` reads config JSON, sets status to `running`, executes prompt in a loop
- [ ] Each iteration writes a result JSON file to `~/.ralph/results/{run_id}/{iteration}.json`
- [ ] Result files pass schema validation
- [ ] Config file's `current_iteration` and `status` are updated after each iteration
- [ ] Loop stops when `max_iterations` is reached (status → `completed`)
- [ ] Loop stops when config `status` is set to `paused` or `completed` externally
- [ ] `/ralph list` prints all config names and statuses
- [ ] `/ralph status <id>` prints config detail including current iteration and run history
- [ ] Error during execution writes a result with `status: "error"` and sets config status to `failed`

## Blocked by

- Issue #1 (scaffold + file protocol)
