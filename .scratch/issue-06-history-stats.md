# Issue #6: 历史记录 + 统计 + 导出

**Labels:** ready-for-agent, AFK

## What to build

A complete history and analytics view for loop runs: browseable iteration history, aggregate statistics, filtering/search, and export.

The Loop Detail page shows the full iteration history across all runs of a config. A stats panel displays total iterations, success/fail counts, total duration, and average iteration time. The Dashboard supports filtering configs by status, template type, and date range, plus a text search on name/prompt. Export functionality lets the user download a run's results as JSON or Markdown.

## Acceptance criteria

- [ ] Loop Detail page shows all iterations across all runs, grouped by run_id
- [ ] Stats panel: total iterations, success count, failure count, total duration, average iteration time
- [ ] GET `/api/configs?status=<status>&template_id=<id>&from=<date>&to=<date>&q=<search>` supports filtering
- [ ] Dashboard filter controls for status, template, date range, and search text
- [ ] GET `/api/configs/{id}/export?format=json` returns all results as a JSON download
- [ ] GET `/api/configs/{id}/export?format=markdown` returns a formatted Markdown document
- [ ] Markdown export includes config summary, iteration table, and per-iteration result text
- [ ] API tests cover filtering combinations, empty results, and export formats

## Blocked by

- Issue #4 (results + polling)
