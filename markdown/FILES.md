# YAFR Directory Layout & Module Map

Concise map of the repository layout and layer responsibilities. Run `find` or `ls` for exhaustive file listings (templates, static assets, individual tests, archived specs/tickets).

## 1. Root & Entrypoints
- `run.py` — main Flask server entrypoint (`--db`, `--host`, `--port`).
- `main.py` — alternate server runner (used by `make server`).
- `process_jobs.py` — standalone background job worker CLI runner.
- `dbanalyzer.py`, `dbupdate.py` — database analysis and update scripts.
- `Makefile`, `Makefile.docker` — dev/test/format/docker commands.
- `Dockerfile`, `docker-compose.yml`, `docker-entrypoint.sh`, `.dockerignore` — container setup.
- `pyproject.toml`, `poetry.lock` — Poetry dependencies and tooling config.
- `README.md` — project overview and quickstart.
- `GEMINI.md` — agent workflow rules and documentation map.

## 2. Documentation (`markdown/`)
- `PROJECT.md` — core overview, CLI commands, SQLite data model, domain rules, coding guidelines.
- `UI.md` — UI conventions, view inventory, screen specifications, search syntax, status badges.
- `URLS.md` — HTML route and JSON API endpoint contracts.
- `ARCHITECTURE.md` — system architecture and subsystem design.
- `DIAGRAMS.md` — architecture and flow diagrams.
- `DECISIONS.md` — recorded design decisions.
- `FILES.md` — this directory layout and layer map.
- `BUGS.md` — known bugs and edge cases.
- `TODO.md` — pending tasks and roadmap.
- `specs/archive/` — completed feature specs.
- `tickets/archive/` — completed implementation tickets.

## 3. Data & Runtime Directories
- `data/` — local SQLite database files (e.g. `table.db`, `input.db`).
- `import/` — sample/staged import files for `JOB_IMPORT_FROM_FILES`.
- `export/` — default export output directory.
- `assets/` — static branding assets (`logo.png`).

## 4. Application Package (`yafr/`)
- `yafr/__init__.py` — package metadata.
- `yafr/app.py` — Flask app factory, blueprint registration, error handlers, teardown hooks.
- `yafr/config.py` — runtime config, paths, defaults, console title helper.
- `yafr/webtoolkit_wrapper.py` — wrapper around `webtoolkit` network/parsing calls.

### `yafr/db/` — Data Access & Repositories
- `session.py` — SQLAlchemy engine, scoped session factory, SQLite pragmas.
- `base_repository.py` — shared CRUD helpers and FIFO storage limits.
- Domain repositories: `entry_repository.py`, `source_repository.py`, `job_repository.py`, `history_repository.py`, `rules_repository.py`, `block_repository.py`, `config_repository.py`, `user_config_repository.py`, `credentials_repository.py`, `gateway_repository.py`, `logging_repository.py`, `search_view_repository.py`, `data_export_repository.py`, `system_operation_repository.py`.

### `yafr/search/` — Query Parsing & SQL Translation
- `parser.py` — search expression parser (`=`, `==`, numeric comparisons, `order:`/`sort:`).
- `query_builder.py` — translates parsed entry queries to SQLAlchemy expressions.
- `source_query_builder.py` — translates source search expressions to SQLAlchemy queries.
- `filters.py` — predefined search filter definitions.

### `yafr/services/` — Domain & Business Logic
- Entry/source builders & services: `base_builder.py`, `entry_builder.py`, `source_builder.py`, `source_service.py`.
- Rules/config/preview: `rule_service.py`, `config_service.py`, `user_config_service.py`, `credentials_service.py`, `preview_service.py`, `search_view_service.py`, `webtools_service.py`.
- Operations/admin: `job_service.py`, `database_service.py`, `schema_service.py`, `import_service.py`.

### `yafr/workers/` — Background Jobs
- `job_executor.py` — sequential job dispatcher, retry/consume handling, idle scheduling.
- `link_jobs.py` — link job compatibility module.
- `jobs/` — job handlers (`base.py`, `registry.py`, `link_jobs.py`, `source_jobs.py`, `import_jobs.py`, `export_jobs.py`, `system_jobs.py`).

### `yafr/web/` — Flask Controllers & JSON API
- `shared.py` — shared route helpers and response utilities.
- HTML route blueprints: `routes_entries.py`, `routes_sources.py`, `routes_jobs.py`, `routes_logs.py`, `routes_rules.py`, `routes_database.py`, `routes_config.py`, `routes_credentials.py`, `routes_gateways.py`, `routes_preview.py`, `routes_import.py`, `routes_export.py`.
- `api/` — lightweight JSON endpoints (`api_entries.py`, `api_sources.py`, `api_jobs.py`, `api_logs.py`, `api_rules.py`, `api_database.py`, `api_config.py`, `api_user_config.py`, `api_history.py`, `api_preview.py`, `api_search_views.py`, `api_import.py`, `api_export.py`, `api_status.py`).

### `yafr/templates/` — Jinja2 Templates
- `base.html` — shared page shell.
- `components/` — shared partials (navbar, search widgets, entry/source items, quick-add modal, filter help).
- Feature folders: `configuration/`, `credentials/`, `database/`, `entries/`, `export/`, `gateways/`, `import/`, `jobs/`, `logs/`, `preview/`, `rules/`, `sources/`.

### `yafr/static/` — Static Assets
- `css/` — `base.css` and `display-*.css` layout stylesheets.
- `js/` — per-view client scripts (`app.js`, `utils.js`, `entries.js`, `sources.js`, `jobs.js`, `logs.js`, `rules.js`, `database.js`, `config.js`, `import.js`, `export.js`, `quick_add.js`).

## 5. Tests (`tests/`)
- Standard library `unittest` suite run via `make test` (`test_*.py` organized by module, repository, service, worker, and API/route group).
