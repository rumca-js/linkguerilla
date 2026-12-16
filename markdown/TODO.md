# TODO

 - use new ConfigurationEntry instance_subtitle to be disapleyd in footer. description is too big
 - use ConfigurationEntry days_to_disable_source
 - use new Entry Rulese from linkarchivetools
- [ ] **Data Export (Additional Formats & Remote)**: Implement OPML export for sources, plain link lists / Markdown / RSS / HTML / ZIP / SQLite formats, and remote/git export targets.
- [ ] **Entry List Batch UI Operations**: Add multi-select checkboxes and batch actions toolbar (bulk delete, batch tagging) to the entry list interface.
- [ ] **Worker Handling on Database Replacement**: Define and implement restart/reconnect mechanism for background worker threads or processes when the active database file is replaced.
- git support? or gitfile support

# DONE

- [x] **Data Export V1 (Local JSON Entries, UI & Background Worker)**: Sandboxed to dedicated `Config.get_export_dir()` (`YAFR_EXPORT_DIR`, defaulting to `export/`), `DataExportRepository`, `ExportService` (batched `NotimeJsonEntryExporter`, `YearlyJsonEntryExporter`, and `DailyJsonEntryExporter` writing `entries.json`, `YYYY/entries.json`, and `YYYY/MM/YYYY-MM-DD/entries.json` respectively), `remote_path` profile configuration in UI/API, `ExportJobHandler` (`JOB_DATA_EXPORT`), daily `export_time` scheduling in `JobExecutor`, `/api/export/*` endpoints, and `ExportView` (`/export`).
- [x] **Data Import (UI & Background Worker)**: Sandboxed to dedicated `Config.get_import_dir()` (`YAFR_IMPORT_DIR`, defaulting to `import/`), `ImportView` (`/import`), `GET /api/import/files`, `POST /api/import/validate-path`, `POST /api/import/enqueue`, `ImportService`, and `ImportJobHandler` (`JOB_IMPORT_FROM_FILES`).
- [x] **Containerization**: Provide `Dockerfile` and `docker-compose.yml` for containerized application and worker deployment.
- [x] **Test Harness Verification**: Standard library `unittest` is used via `make test` / `python -m unittest discover tests` (unused `conftest.py` removed; `ARCHITECTURE.md` and `FILES.md` updated).
- [x] **Source Detail Fetch Action**: Source detail fetch/update enqueues background job `JOB_PROCESS_SOURCE = "process-source"`.
- [x] **Entry List Screen**: Comprehensive list view of entries supporting multiple display layouts, filtering, and pagination.
- [x] **Sources List Screen**: Management interface for RSS/Atom and Email sources with status indicators and search.
- [x] **Database Administration Screen**: SQLite database statistics, table row counts, cache clearing, and table schema maintenance.
- [x] **Configuration Screen**: Application configuration editor for link policies, display styles, crawling limits, and feature toggles.
- [x] **Configuration Constants from linkarchivetools**: `yafr/web/shared.py` uses `DISPLAY_TYPE` and `DISPLAY_STYLE` definitions from `linkarchivetools.model.configurationentry` (`ConfigurationEntryService`).
- [x] **Compact vs Links-Only Layouts**: Compact layout displays high-density tabular view with metadata, icons, and action buttons; Links-only layout displays strictly one link per line without additional data.
- [x] **Copy Links to Clipboard in Entry List**: Added button in `yafr/templates/entries/list.html` to copy entry links to clipboard with visual feedback.
- [x] **Jobs Screen**: Interface for monitoring, filtering, pausing, resuming, and clearing queued and executing background jobs.
- [x] **Logs Screen**: Interface for viewing application logs with level filtering, Clear All, clear by severity, and row-level batch deletion.
- [x] **AppLoggingHandler & NOTIFICATION Log Level**: Introduced `NOTIFICATION` (25) severity level, `AppLoggingHandler` routing `NOTIFICATION`/`WARNING`/`ERROR`/`CRITICAL` to `applogging` table, and UI level filter.
- [x] **Search Views Management**: Interface in Configuration to add, edit, and order custom search views (`SearchView`: name, default, priority, filter_statement, order_by).
- [x] **Entry Detail & Edit Screens**: Implemented `EntryDetailView` (`/entries/<id>`) with media preview, voting, tags editing, read-later toggle, status controls, and `EntryEditScreen` (`/entries/new`, `/entries/<id>/edit`).
- [x] **Link Source Process Job**: Background worker handler for fetching and parsing RSS feeds, extracting entries, and updating operational metadata.
- [x] **Link Update Data Background Job**: `JOB_LINK_UPDATE_DATA = "link-update-data"` enqueued when links are added by user; worker thread fetches `BaseUrl`/`RemoteUrl` title and description and updates entry metadata.
- [x] **WebTools Direct Parsing (No BeautifulSoup / Response Fallback)**: Direct parsing of titles, descriptions, `date_published`, author, album, language, thumbnail, etc., via `webtoolkit`. Fallback on raw response and BeautifulSoup removed.
- [x] **Link Metadata & Dead Link Detection**: Link update job updates title, description, `date_published`, author, album, language, thumbnail, and dead link status (`status_code >= 400`).
- [x] **Block Entries & Block Lists**: Repositories, views, and import/splitting logic for `blockentries` and `blockentrylist` tables.
- [x] **Batch Add Sources**: Batch ingestion interface to submit multiple RSS/Atom feed sources simultaneously.
- [x] **URL Preview Screen (`/preview`)**: Dynamic preview screen to inspect link metadata via `WebToolsService` / `PreviewService`, evaluate blocking rules, view media embeds, and extract feed entries.
- [x] **Entry Rules & Interactive Rule Testing**: Implemented `EntryRulesScreen` (`/rules`) for URL regex rules (block, trust, auto-tag) and interactive link testing against rules and block entries.
- [x] **Remote Database Download**: Download, validate, and atomically replace the active SQLite database from a remote URL via `DatabaseService.replace_database_from_url` and `POST /api/database/replace-from-url`.
- [x] **UI Polish & Status Indicators**: Addressed search filter/order combobox layout in search widgets and implemented background worker status badge (`#worker-badge` polling `/api/status/worker`) and online indication.
- [x] **Link Validation & Sanitization**: Fully implemented via `EntryBuilder.sanitize_url` and `POST /api/entries/validate-link` (URL scheme normalization, non-WWW stripping, HTTPS upgrades, configuration policy checks, and interactive user suggestions in Quick Add modal).
- [x] **Link Batch API Operations**: Implemented backend batch deletion (`POST /api/entries/batch-delete`) and batch insertion (`POST /api/entries/batch-add`) for up to 200 links.
- [x] **System Operations Table (Worker Heartbeat)**: Implemented `SystemOperationRepository` and `systemoperation` table to track background worker heartbeats, liveness, and thread status via `/api/status/worker`.
- [x] **Page Properties / Dynamic URL Inspection**: Implemented dedicated `UrlPreview` (`/preview`) view and `PreviewService` inspecting live HTTP status codes, metadata, OpenGraph tags, player embeds, and feed entries.
- [x] **Source List Sorting by Errors**: Implemented "by Errors" sort option in source list search widget and `SourceSearchQueryBuilder` ordering by `consecutive_errors DESC nullslast`.
- [x] use UserConfigService to obtain default user
- [x] use UserConfig to manage display style
