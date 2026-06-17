# Issue #4: 结果展示 + 实时轮询

**Labels:** ready-for-agent, AFK

## What to build

The first complete data flow: Claude Code writes results → Web backend ingests them → frontend polls and displays live progress.

The FastAPI backend periodically scans `~/.ralph/results/` for new result files, parses and ingests them into SQLite. A polling API endpoint (`GET /api/configs/{id}/results?since=<timestamp>`) returns results newer than the given timestamp. The Vue frontend polls this endpoint every 3 seconds when viewing an active loop, displaying each iteration's result text, status, and timing. A progress indicator shows "Iteration N of M".

## Acceptance criteria

- [ ] Backend scans `~/.ralph/results/` and ingests new result JSON files into SQLite
- [ ] Duplicate result files (same run_id + iteration) are not re-ingested
- [ ] GET `/api/configs/{id}/results` returns all results for a config, ordered by iteration
- [ ] GET `/api/configs/{id}/results?since=<iso-timestamp>` returns only newer results
- [ ] Loop Detail page shows each iteration as a card/row: iteration number, status badge, result text, duration
- [ ] Progress indicator shows "Iteration N / M" based on config's current_iteration and max_iterations
- [ ] Frontend polls every 3 seconds while a loop has status `running`
- [ ] Polling stops when loop status changes to `completed`, `failed`, or `paused`
- [ ] API tests cover result ingestion, deduplication, and filtered queries

## Blocked by

- Issue #2 (create loop config)
- Issue #3 (skill execution)
