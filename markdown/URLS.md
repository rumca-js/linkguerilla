# YAFR URL & Endpoint Specification

Synchronized route inventory for YAFR covering HTML views, form actions, and JSON API endpoints (153 active routes).

## 1. HTML Views & Form Actions

### Entries (`yafr/web/routes_entries.py`)
- `GET /` or `GET /entries` — EntriesListView (search view; supports `order_by` / `order` query parameter). Offline: Yes.
- `GET /entries/<int:id>` — EntryDetailView (metadata, media embed, voting, tags, comments, transitions). Offline: Yes.
- `GET, POST /entries/new` — EntryEditScreen (create entry). Offline: Yes.
- `GET, POST /entries/<int:id>/edit` — EntryEditScreen (edit entry). Offline: Yes.

### Sources (`yafr/web/routes_sources.py`)
- `GET /sources` — SourcesListView (RSS/Email/Parse sources list, search, refresh status). Offline: Yes.
- `GET /sources/<int:id>` — SourceDetailScreen (source metrics, hashes, fetch/convert actions). Offline: Yes.
- `GET, POST /sources/new/rss` — SourceRssEditScreen (create RSS source). Offline: Yes.
- `GET, POST /sources/<int:id>/edit-rss` — SourceRssEditScreen (edit RSS source). Offline: Yes.
- `GET, POST /sources/new/email` — SourceEmailEditScreen (create IMAP email source and credentials). Offline: Yes.
- `GET, POST /sources/<int:id>/edit-email` — SourceEmailEditScreen (edit IMAP email source). Offline: Yes.
- `GET, POST /sources/new/parse` — SourceParseEditScreen (create custom parse source). Offline: Yes.
- `GET, POST /sources/<int:id>/edit-parse` — SourceParseEditScreen (edit parse source). Offline: Yes.
- `POST /sources/<int:id>/convert` — convert source type between RSS and Parse. Offline: Yes.

### Credentials (`yafr/web/routes_credentials.py`)
- `GET /credentials` — CredentialsScreen (list stored IMAP credentials). Offline: Yes.
- `GET, POST /credentials/add` — create credential record. Offline: Yes.
- `GET, POST /credentials/<int:credential_id>/edit` — edit credential record. Offline: Yes.
- `POST /credentials/<int:credential_id>/delete` — delete credential record. Offline: Yes.

### Jobs (`yafr/web/routes_jobs.py`)
- `GET /jobs` — JobsView (pending/active background jobs). Offline: Yes.
- `POST /jobs/clear-all` — clear all jobs (form action). Offline: Yes.
- `POST /jobs/clear-errors` — clear failed jobs (form action). Offline: Yes.
- `GET /jobs/history` — JobHistoryView (`backgroundjobhistory`). Offline: Yes.
- `POST /jobs/history/clear` — clear job history (form action). Offline: Yes.

### Logs (`yafr/web/routes_logs.py`)
- `GET /logs` — LogsView (`applogging` viewer with level filters and batch delete). Offline: Yes.

### Rules & Block Lists (`yafr/web/routes_rules.py`)
- `GET /rules` — EntryRulesScreen (list URL regex rules). Offline: Yes.
- `GET, POST /rules/add` — create entry rule. Offline: Yes.
- `GET, POST /rules/<int:id>/edit` — edit entry rule. Offline: Yes.
- `POST /rules/<int:id>/delete` — delete entry rule. Offline: Yes.
- `POST /rules/<int:id>/toggle` — toggle rule enabled state. Offline: Yes.
- `POST /rules/test` — evaluate candidate URL against rules (form action). Offline: Yes.
- `GET /rules/blocked-urls` (alias: `GET /rules/block-entries`) — BlockEntriesScreen (paginated/searchable BlockEntry list). Offline: Yes.
- `GET, POST /rules/block-url` — add blocked URL entry. Offline: Yes.
- `POST /rules/block-entry/<int:id>/delete` — delete single BlockEntry. Offline: Yes.
- `POST /rules/blocked-urls/batch-delete` — batch delete BlockEntry items. Offline: Yes.
- `GET /rules/block-lists` — BlockListsScreen (manage BlockEntryList records). Offline: Yes.
- `POST /rules/block-lists/add` — add BlockEntryList. Offline: Yes.
- `POST /rules/block-lists/<int:id>/delete` — delete BlockEntryList. Offline: Yes.
- `POST /rules/block-lists/<int:id>/process` — process/ingest BlockEntryList. Offline: Yes.
- `POST /rules/block-lists/batch-delete` — batch delete BlockEntryList items. Offline: Yes.

### Gateways (`yafr/web/routes_gateways.py`)
- `GET, POST /gateways` — GatewaysEditView (add, remove, or reset gateways). Offline: Yes.

### Configuration (`yafr/web/routes_config.py`)
- `GET /configuration` — ConfigurationView (display settings, presets, retention switches, search views). Offline: Yes.
- `POST /configuration` — update configuration settings. Offline: Yes.
- `POST /configuration/search-views/save` — create or update SearchView (form action). Offline: Yes.
- `POST /configuration/search-views/<int:view_id>/default` — set default SearchView (form action). Offline: Yes.
- `POST /configuration/search-views/<int:view_id>/delete` — delete SearchView (form action). Offline: Yes.

### Database (`yafr/web/routes_database.py`)
- `GET /database` — DatabaseView (storage info, row counts, clear/truncate, alter column, fix schema, replace DB). Offline: Yes.

### Preview (`yafr/web/routes_preview.py`)
- `GET, POST /preview` — UrlPreview (dynamic metadata extraction via `webtools_service.py` and rule check). Offline: Partial (live fetch requires internet).

### Import & Export (`yafr/web/routes_import.py`, `yafr/web/routes_export.py`)
- `GET /import` — ImportView (select host path, target model, enqueue import job). Offline: Yes.
- `GET /export` — ExportView (manage DataExport profiles and browse/download exported files). Offline: Yes.

Note: `GET /status` and `GET /about` HTML routes do not currently exist in the application.

## 2. JSON API Endpoints

### 2.1 Entries (`/api/entries`)
- `POST /api/entries/<int:entry_id>/vote` — set entry vote (-100 to 100).
- `POST /api/entries/<int:entry_id>/bookmark` — toggle bookmark status.
- `POST /api/entries/<int:entry_id>/read-later` — toggle Read Later status.
- `POST /api/entries/<int:entry_id>/visit` — record entry visit and optional transition (`from_entry_id`).
- `POST /api/entries/<int:entry_id>/status` — set explicit `manual_status_code`.
- `POST /api/entries/<int:entry_id>/mark-active` — set `manual_status_code = 200`.
- `POST /api/entries/<int:entry_id>/mark-dead` — set `manual_status_code = 400`.
- `POST /api/entries/<int:entry_id>/update-data` — enqueue `link-update-data` job (requires internet).
- `POST /api/entries/<int:entry_id>/update-social` (alias: `POST /api/entries/<int:entry_id>/download-social`) — enqueue `link-download-social` job (requires internet).
- `GET /api/entries/<int:entry_id>/jobs` — list active and historical jobs connected to entry.
- `POST /api/entries/<int:entry_id>/reset-data` — reset extracted metadata for entry.
- `POST /api/entries/<int:entry_id>/tags` — update entry tags.
- `DELETE /api/entries/<int:entry_id>` — delete entry and cascade dependent records.
- `POST /api/entries/batch-delete` — delete multiple entries in one transaction.
- `POST /api/entries/validate-link` — validate URL, check duplicates/policy, return cleanup propositions.
- `POST /api/entries/quick-add` — create single entry via AJAX.
- `POST /api/entries/batch-add` — batch insert up to 200 links.

### 2.2 History & Autocomplete (`/api/history`)
- `GET /api/history` — list retained distinct search history (limit 300).
- `DELETE /api/history` — clear all stored search history.
- `GET /api/history/autocomplete` — prefix-filtered search suggestions (`q`, limit 10).
- `DELETE /api/history/search` — delete all occurrences of one exact search query.

Note: replaces legacy `GET /api/entries/search-history`.

### 2.3 Sources (`/api/sources`)
- `POST /api/sources/test-email-connection` — validate IMAP email connection settings (requires network).
- `POST /api/sources/<int:source_id>/fetch` — trigger fetch job for one source (requires internet).
- `POST /api/sources/<int:source_id>/disable` — set `enabled = False`.
- `POST /api/sources/<int:source_id>/enable` — set `enabled = True`.
- `POST /api/sources/<int:source_id>/convert` — convert source between RSS and Parse (unfilled allowed).
- `DELETE /api/sources/<int:source_id>` — delete source and cascade `sourceoperationaldata`.
- `GET /api/sources/<int:source_id>/related-urls` — discover feeds and alternate URLs via `webtoolkit.BaseUrl` (requires internet).
- `POST /api/sources/batch-add` — batch add sources.
- `POST /api/sources/batch-delete` — batch delete sources.
- `POST /api/sources/fetch-all` — trigger batch refresh for outdated/errored sources (requires internet).
- `GET /api/sources/refresh-status` — poll active source refresh progress.

### 2.4 Jobs (`/api/jobs`)
- `GET /api/jobs` — list queued/active background jobs.
- `POST /api/jobs/create` — enqueue a background job (deduplicated).
- `POST /api/jobs/<int:job_id>/pause` — pause/disable job.
- `POST /api/jobs/<int:job_id>/resume` — resume/enable job.
- `DELETE /api/jobs/<int:job_id>` — delete single job.
- `POST /api/jobs/batch-action` — batch pause/resume/delete jobs.
- `POST /api/jobs/clear-all` — clear all queued jobs.
- `POST /api/jobs/clear-errors` — clear all failed jobs.
- `GET /api/jobs/history` — list archived job history records.
- `POST /api/jobs/history/clear` — clear archived job history.

### 2.5 Rules & Preview (`/api/rules`, `/api/preview`)
- `POST /api/rules/test` — evaluate candidate URL against entry rules and block entries.
- `POST /api/preview/inspect` — inspect metadata, media embeds, feed links, and block status for a URL (requires internet).

### 2.6 Database & Schema (`/api/database`)
- `GET /api/database/stats` — database file metrics, timestamps, and table row counts.
- `POST /api/database/update-name` — update instance display title.
- `POST /api/database/clear-search-history` — truncate `searchhistory`.
- `POST /api/database/clear-visited` — truncate `entryvisithistory`.
- `POST /api/database/clear-read-later` — truncate `readlater`.
- `POST /api/database/clear-social-data` — truncate `socialdata`.
- `POST /api/database/clear-sources` — truncate sources and `sourceoperationaldata`.
- `POST /api/database/clear-links` — truncate `linkdatamodel` and cascade dependent tables.
- `POST /api/database/truncate-table/<table_name>` — truncate arbitrary database table.
- `POST /api/database/replace-from-url` — download, validate, and atomically swap active SQLite DB (requires internet).
- `GET /api/database/tables` — list database and model-defined tables sorted by name.
- `GET /api/database/tables/<table_name>/columns` — inspect table columns sorted alphabetically by name.
- `POST /api/database/alter-column-default` — update column default/nullability and optionally backfill NULLs.
- `GET /api/database/tables/<table_name>/schema-diff` — diff table schema against `linkarchivetools.model.definitions` (column lists sorted by name).
- `POST /api/database/tables/<table_name>/fix` — synchronize table schema with definitions and optionally reapply defaults.
- `POST /api/database/fix-all` — scan and fix all outdated model-defined tables.

### 2.7 Configuration (`/api/config`)
- `GET /api/config` — return current `ConfigurationEntry` settings.
- `POST /api/config/update` — update `ConfigurationEntry` fields.
- `POST /api/config/reset` — reset configuration to defaults.
- `GET /api/config/features` (alias: `GET /api/config/enable`) — list feature toggle states.
- `GET, POST /api/config/enable/<feature_name>` — read or toggle a named feature flag.
- `POST /api/config/enable-background-jobs` — toggle background job execution.
- `POST /api/config/enable-social-data` — toggle social data feature.
- `POST /api/config/enable-crawling` — toggle crawling feature.
- `GET /api/config/webtools-status` — return current WebTools connectivity/config status.
- `POST /api/config/test-webtools` — actively test configured WebTools endpoint (requires internet).

### 2.8 User Configuration (`/api/user-config`)
- `GET /api/user-config` — return current `UserConfig` preferences.
- `POST /api/user-config/style` — update display style (`style-light`, `style-dark`).
- `POST /api/user-config/display-type` — update display layout type.
- `POST /api/user-config/preset` — apply display preset (`Search Engine`, `Gallery`, `News`).
- `POST /api/user-config/update` — update `UserConfig` fields.
- `POST /api/user-config/reset` — reset `UserConfig` to defaults.

### 2.9 SearchViews (`/api/search-views`)
- `GET /api/search-views` — list SearchView definitions.
- `POST /api/search-views` — create SearchView.
- `GET /api/search-views/<int:view_id>` — retrieve single SearchView.
- `POST, PUT /api/search-views/<int:view_id>` — update SearchView.
- `DELETE /api/search-views/<int:view_id>` — delete SearchView.
- `POST /api/search-views/<int:view_id>/set-default` — mark SearchView as default.

### 2.10 System Status (`/api/status`)
- `GET /api/status` (alias: `GET /api/status/`) — operational health indications (`worker`, `webtools`, `database`, `sources`, `jobs`) and pill badge counts.
- `GET /api/status/worker` — worker heartbeat and loop progress info.

### 2.11 Application Logs (`/api/logs`)
- `GET /api/logs` — query `applogging` entries with level filtering.
- `DELETE /api/logs/<int:log_id>` — delete single log entry.
- `POST /api/logs/batch-delete` — batch delete selected log entries.
- `POST /api/logs/clear` — clear all logs or logs matching a severity level.

### 2.12 Import (`/api/import`)
- `GET /api/import/files` — list available files in import directory.
- `POST /api/import/validate-path` — validate host file or directory path for import.
- `POST /api/import/enqueue` — enqueue `JOB_IMPORT_FROM_FILES` job.
- `POST /api/import/delete-file` — delete file from import directory.
- `GET /api/import/jobs` — list import-related background jobs.

### 2.13 Export (`/api/export`)
- `GET /api/export/configs` — list `DataExport` profiles.
- `POST /api/export/configs` — create `DataExport` profile.
- `PUT /api/export/configs/<int:config_id>` — update `DataExport` profile.
- `DELETE /api/export/configs/<int:config_id>` — delete `DataExport` profile.
- `POST /api/export/enqueue` — enqueue export job(s).
- `GET /api/export/files` — list generated export files under export dir.
- `GET /api/export/download/<path:filepath>` — download exported file (sandboxed).
