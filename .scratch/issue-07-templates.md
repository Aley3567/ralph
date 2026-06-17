# Issue #7: 模板系统

**Labels:** ready-for-agent, AFK

## What to build

A template system with preset and user-created templates, enabling quick loop setup from proven patterns.

Three preset templates are bundled with the app: (1) Code Quality Check — prompt for lint + test + security scan, (2) ML Experiment Loop — prompt for train + evaluate + suggest parameters, (3) Generic Automation — minimal template with just prompt and iteration count. Preset templates are read-only. Users can save any config as a new template, clone an existing template and modify it, or delete user-created templates.

The Templates page lists all templates (preset first, then user-created), each showing name, description, and a "Use" button to create a new config from it.

## Acceptance criteria

- [ ] Three preset templates are loaded on first startup into `~/.ralph/templates/` and SQLite
- [ ] Preset templates have `is_preset: true` and cannot be edited or deleted via API
- [ ] GET `/api/templates` returns all templates, preset first
- [ ] POST `/api/templates` creates a user template from a config (strips runtime fields)
- [ ] POST `/api/configs/from-template/{template_id}` creates a new config pre-filled from a template
- [ ] PUT `/api/templates/{id}` updates a user template (rejects preset)
- [ ] DELETE `/api/templates/{id}` deletes a user template (rejects preset)
- [ ] Templates page lists all templates with name, description, preset badge, and "Use" / "Clone" / "Delete" actions
- [ ] "Clone" creates a copy of the template with "(Copy)" appended to the name
- [ ] API tests cover CRUD, preset protection, and template instantiation

## Blocked by

- Issue #2 (create loop config)
