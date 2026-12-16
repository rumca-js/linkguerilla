# YAFR URL & Endpoint Specification

This document details the complete routing matrix for YAFR, encompassing both **HTML Page Views** and **RESTful JSON API Endpoints**.

---

## 1. HTML View Routes (Page Navigation)

| Route Path | HTTP Method | View / Screen | Purpose & Behavior | Offline Capable? |
| :--- | :--- | :--- | :--- | :--- |
| `/` or `/entries` | `GET` | **EntriesListView** | Default Google-like search view. If query is empty, displays a prominent centered search input. If query is present, displays search input at the top with results list, filter dropdown, and batch controls. Supports `order_by` (or `order`) query parameter (e.g. `order_by=-date_dead_since` to sort dead entries first). | **Yes** |
| `/entries/<int:id>` | `GET` | **EntryDetailView** | Displays complete metadata for a single entry, video playback frame (if YouTube/video), vote widget, tags with edit icon, comments, and entry navigation transition pane. | **Yes** |
| `/entries/new` | `GET`, `POST` | **EntryEditScreen** | Form to manually create a new link entry. | **Yes** |
| `/entries/<int:id>/edit`| `GET`, `POST` | **EntryEditScreen** | Form to edit existing link entry metadata (title, URL, description, tags, author, language). | **Yes** |
| `/sources` | `GET` | **SourcesListView** | Displays list of sources (RSS/Email) with pull-to-refresh, refresh progress bar, search input, outdated red dot badges, and consecutive error badges. | **Yes** |
| `/sources/<int:id>` | `GET` | **SourceDetailScreen** | Displays detailed source metrics, operational hash status (`page_hash`, `body_hash`), fetch history, and fetch trigger button. | **Yes** |
| `/sources/new/rss` | `GET`, `POST` | **SourceRssEditScreen** | Form to add or edit an RSS source. | **Yes** |
| `/sources/<int:id>/edit-rss` | `GET`, `POST` | **SourceRssEditScreen** | Form to edit an existing RSS source. | **Yes** |
| `/sources/new/email` | `GET`, `POST` | **SourceEmailEditScreen** | Form to configure an IMAP Email source (server host, port, credentials). Saves credentials into `credentials` table. | **Yes** |
| `/sources/<int:id>/edit-email`| `GET`, `POST` | **SourceEmailEditScreen** | Form to edit an existing IMAP Email source. | **Yes** |
| `/sources/new/parse` | `GET`, `POST` | **SourceParseEditScreen** | Form to configure custom XPath/HTML parsing source. | **Yes** |
| `/sources/<int:id>/edit-parse`| `GET`, `POST` | **SourceParseEditScreen** | Form to edit an existing parse source. | **Yes** |
| `/sources/<int:id>/convert`   | `POST`        | **SourceDetailScreen** | Converts source type between RSS and Parse (or unfilled to RSS/Parse). | **Yes** |
| `/credentials` | `GET` | **CredentialsScreen** | Displays and manages stored email/IMAP credentials. | **Yes** |
| `/jobs` | `GET` | **JobsView** | Displays table of background jobs, orderable by priority, date created, or error count, with type filters and pause/resume/delete actions. | **Yes** |
| `/jobs/history` | `GET` | **JobHistoryView** | Displays table of historical completed background jobs (`backgroundjobhistory`), filterable by job type and sortable by date, with clear history action. | **Yes** |
| `/logs` | `GET` | **LogsView** | Displays entries from `applogging` table, filterable by severity level (DEBUG, INFO, NOTIFICATION, WARNING, ERROR, CRITICAL). Provides row selection checkboxes with batch delete, single delete, and clearing all or level-filtered logs. | **Yes** |
| `/rules` | `GET`, `POST` | **EntryRulesScreen** | Displays and configures URL regex rules (`trigger_rule_url`), actions (block, trust, auto-tag), and age limits. Provides an interactive "Test Link" tool to evaluate how rules and block entries affect candidate URLs. | **Yes** |
| `/rules/blocked-urls` | `GET` | **BlockEntriesScreen** | Displays and manages individual BlockEntry records (blocked URLs/domains) with search, pagination, and deletion controls. | **Yes** |
| `/rules/block-lists` | `GET` | **BlockListsScreen** | Displays and manages plain text block lists with ingestion and parsing controls. | **Yes** |
| `/gateways` | `GET`, `POST` | **GatewaysEditView** | Lists gateways in the active database and allows adding, removing, or resetting the set to built-in defaults. | **Yes** |
| `/database` | `GET` | **DatabaseView** | Displays database path, creation date, last refresh, row counts, cache clear buttons, and remote DB download form. | **Yes** |
| `/status` | `GET` | **StatusView** | Displays health of the application, background task runner status, active worker loops, and network connectivity state. | **Yes** |
| `/configuration` | `GET`, `POST` | **ConfigurationView** | Allows user to modify display styles (`style-light`, `style-dark`), display types (`standard`, `gallery`, etc.), alphas, and quotas. | **Yes** |
| `/about` | `GET` | **AboutScreen** | Displays application version, project links, and system environment info. | **Yes** |
| `/preview` | `GET` | **UrlPreview** | Dedicated link preview screen displaying dynamic metadata obtained via `webtools_service.py` (title, description, author, thumbnail, status code, embed player, feed entries, and content links) and indicating whether the URL is blocked by an entry rule or block entry. | **Yes** (embeds/metadata require internet) |
| `/import` | `GET` | **ImportView** | Displays form to select host filesystem files or directories, configure target model (auto-detect, links, sources), select duplicate skip policy, and enqueue background import jobs. | **Yes** |

---

## 2. RESTful JSON API Endpoints

Following the project requirement to **"prefer having small server functions that return JSON data"**, all client-side interactions and background updates use lightweight JSON endpoints.

### 2.1 Entry API (`/api/entries`)

#### `GET /api/entries/search-history`
- **Purpose**: Provides autocomplete search query suggestions based on past queries stored in `SearchHistory`.
- **Query Parameters**:
  - `q` (string, optional): Search prefix substring.
  - `limit` (int, default `10`): Max suggestions to return.
- **Response**:
  ```json
  {
    "success": true,
    "suggestions": ["python tutorials", "sqlite performance", "yt-dlp tricks"]
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/vote`
- **Purpose**: Submits or updates a user rating vote (-100 to 100) for an entry.
- **Request Body**:
  ```json
  { "vote": 75 }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "page_rating_votes": 75,
    "message": "Vote recorded."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/read-later`
- **Purpose**: Toggles Read Later bookmark status for an entry.
- **Request Body**: None (toggles state) or `{ "active": true }`.
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "is_read_later": true
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/mark-active`
- **Purpose**: Sets `manual_status_code = 200` (marking the entry as verified active).
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "manual_status_code": 200
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/mark-dead`
- **Purpose**: Sets `manual_status_code = 400` (marking the entry as dead, applying dead alpha styling).
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "manual_status_code": 400
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/update-data`
- **Purpose**: Enqueues or executes an immediate metadata refresh for the entry link via `webtoolkit`/`yt-dlp`.
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "job_id": 105,
    "message": "Link update queued."
  }
  ```
- **Offline Capable**: No (requires internet). Disabled if offline.

#### `POST /api/entries/<int:id>/update-social`
- **Purpose**: Enqueues background social metadata and engagement stats download (`link-download-social`) for the entry.
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "job_id": 106,
    "message": "Social data download queued."
  }
  ```
- **Offline Capable**: No (requires internet). Disabled if offline.

#### `GET /api/entries/<int:id>/jobs`
- **Purpose**: Retrieves all background jobs (both currently queued/active and history) connected to the entry (matched by entry ID or entry URL).
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "jobs": [
      {
        "id": 106,
        "job": "link-download-social",
        "subject": "42",
        "task": null,
        "args": null,
        "priority": 1,
        "errors": 0,
        "enabled": true,
        "date_created": "2026-10-26T18:00:00Z"
      }
    ],
    "history": [],
    "total_active": 1,
    "total_history": 0,
    "message": "Connected jobs retrieved."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/reset-data`
- **Purpose**: Resets extracted metadata (hashes, description, thumbnails) back to raw state.
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "message": "Link data reset."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/visit`
- **Purpose**: Records entry visit in `entryvisithistory` and logs navigation transition in `entrytransitionhistory` if navigated from a previous entry.
- **Request Body**:
  ```json
  { "from_entry_id": 39 }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "visit_count": 5
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/<int:id>/tags`
- **Purpose**: Updates tags for an entry. Updates `entrycompactedtags` and global `compactedtags` table.
- **Request Body**:
  ```json
  { "tags": ["python", "sqlite", "news"] }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "tags": ["python", "sqlite", "news"]
  }
  ```
- **Offline Capable**: Yes.

#### `DELETE /api/entries/<int:id>`
- **Purpose**: Removes an entry and cascades deletion to dependent rows (`entrycompactedtags`, `socialdata`, `readlater`, `entryvisithistory`).
- **Response**:
  ```json
  {
    "success": true,
    "deleted_id": 42,
    "message": "Entry and associated data removed."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/batch-delete`
- **Purpose**: Removes multiple selected entries in a single transaction.
- **Request Body**:
  ```json
  { "entry_ids": [10, 11, 15, 22] }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "deleted_count": 4
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/validate-link`
- **Purpose**: Validates a candidate URL against `UrlLocation` and `EntryBuilder`, checking duplicate status, policy allowance, and generating clickable propositions (clean URL, no-slash, no-www, https).
- **Request Body**:
  ```json
  { "url": "https://www.example.com/item/" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "url": "https://www.example.com/item/",
    "cleaned_url": "https://example.com/item",
    "is_web_link": true,
    "is_duplicate": false,
    "allowed": true,
    "rejection_reason": null,
    "propositions": [
      { "label": "Cleaned URL", "url": "https://example.com/item" },
      { "label": "Remove trailing /", "url": "https://www.example.com/item" },
      { "label": "Remove www", "url": "https://example.com/item/" }
    ]
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/quick-add`
- **Purpose**: Fast AJAX creation of a single link entry with optional metadata.
- **Request Body**:
  ```json
  {
    "link": "https://example.com/article",
    "title": "Article Title",
    "tags": ["tech", "news"],
    "description": "Optional notes",
    "read_later": true,
    "ignore_policy": false
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "entry_id": 42,
    "link": "https://example.com/article",
    "title": "Article Title",
    "message": "Entry created successfully."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/entries/batch-add`
- **Purpose**: Batch insertion of up to 200 links via textarea submission.
- **Request Body**:
  ```json
  {
    "links": ["https://example.com/link1", "https://example.com/link2"],
    "tags": ["batch", "imported"],
    "read_later": false,
    "ignore_policy": false
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "total_submitted": 2,
    "added_count": 2,
    "duplicate_count": 0,
    "rejected_count": 0,
    "entries": [{ "id": 43, "link": "https://example.com/link1" }]
  }
  ```
- **Offline Capable**: Yes.

---

### 2.2 Source API (`/api/sources`)

#### `POST /api/sources/<int:id>/fetch`
- **Purpose**: Triggers an immediate refresh/fetch of a specific source (RSS/Email).
- **Response**:
  ```json
  {
    "success": true,
    "source_id": 7,
    "status": "fetching",
    "message": "Fetch started."
  }
  ```
- **Offline Capable**: No (requires internet).

#### `POST /api/sources/<int:id>/disable`
- **Purpose**: Sets `enabled = False` on the source.
- **Response**:
  ```json
  {
    "success": true,
    "source_id": 7,
    "enabled": false
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/sources/<int:id>/enable`
- **Purpose**: Sets `enabled = True` on the source.
- **Response**:
  ```json
  {
    "success": true,
    "source_id": 7,
    "enabled": true
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/sources/<int:id>/convert`
- **Purpose**: Converts a source's type between RSS and Parse (or unfilled source type to RSS or Parse). Email sources cannot be converted.
- **Request Body**:
  ```json
  { "target_type": "PARSE" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "source_id": 7,
    "source_type": "PARSE",
    "message": "Source converted to PARSE successfully."
  }
  ```
- **Offline Capable**: Yes.

#### `DELETE /api/sources/<int:id>`
- **Purpose**: Removes a source and cascades deletion to `sourceoperationaldata`.
- **Response**:
  ```json
  {
    "success": true,
    "deleted_source_id": 7
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/sources/<int:id>/related-urls`
- **Purpose**: Discovers related URLs and feeds for a source by querying `webtoolkit.BaseUrl(url).get_feeds()` and `BaseUrl(url).get_urls()`. Returns discovered feed URLs and alternate URL variants (such as canonical and channel links) that are unique and differ from the source's stored URL.
- **Response**:
  ```json
  {
    "success": true,
    "source_id": 7,
    "source_url": "https://example.com",
    "feeds": [
      "https://example.com/feed.xml"
    ],
    "urls": [
      {
        "label": "link_canonical",
        "url": "https://example.com/canonical"
      }
    ],
    "error": null
  }
  ```
- **Offline Capable**: No (requires internet/live probe).

#### `POST /api/sources/fetch-all`
- **Purpose**: Triggers a batch refresh for all outdated sources (`date_fetched > 1h`) or sources with consecutive errors.
- **Request Body**:
  ```json
  { "include_errors": true }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "queued_sources_count": 12,
    "message": "Batch refresh initiated."
  }
  ```
- **Offline Capable**: No (requires internet).

#### `GET /api/sources/refresh-status`
- **Purpose**: Returns progress data for the linear progress bar during source refresh operations.
- **Response**:
  ```json
  {
    "is_running": true,
    "total_sources": 12,
    "completed_sources": 5,
    "current_source_title": "Linux News Weekly",
    "percentage": 41.6,
    "errors_encountered": 0
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/sources/batch-delete`
- **Purpose**: Deletes multiple selected sources.
- **Request Body**:
  ```json
  { "source_ids": [2, 5, 8] }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "deleted_count": 3
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/sources/batch-add`
- **Purpose**: Batch ingestion of up to 100 source URLs from the **Add Multiple URLs** modal on `SourcesListView`. Each entry may include an optional `source_type`; if omitted, `source_type` is stored as `NULL` for later auto-resolution.
- **Request Body**:
  ```json
  {
    "sources": [
      { "url": "https://example.com/feed.xml", "source_type": "RSS" },
      { "url": "https://example.com/page",     "source_type": "PARSE" },
      { "url": "https://another.com/atom" }
    ]
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "added_count": 2,
    "duplicate_count": 1,
    "invalid_count": 0,
    "added": [
      { "id": 10, "url": "https://example.com/feed.xml", "source_type": "RSS" },
      { "id": 11, "url": "https://another.com/atom",     "source_type": null }
    ],
    "message": "Added 2 sources, 1 duplicates skipped."
  }
  ```
- **Offline Capable**: Yes.

---

### 2.3 Job API (`/api/jobs`)

#### `POST /api/jobs/create`
- **Purpose**: Adds a new background task to `backgroundjob`.
- **Request Body**:
  ```json
  {
    "job": "link-update-data",
    "subject": "https://example.com/item",
    "priority": 1,
    "args": "{\"download_media\": true}"
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "job_id": 204
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/jobs/<int:id>/pause`
- **Purpose**: Pauses a pending job (`enabled = False`).
- **Response**:
  ```json
  {
    "success": true,
    "job_id": 204,
    "enabled": false
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/jobs/<int:id>/resume`
- **Purpose**: Resumes a paused job (`enabled = True`).
- **Response**:
  ```json
  {
    "success": true,
    "job_id": 204,
    "enabled": true
  }
  ```
- **Offline Capable**: Yes.

#### `DELETE /api/jobs/<int:id>`
- **Purpose**: Removes a job from the queue.
- **Response**:
  ```json
  {
    "success": true,
    "deleted_job_id": 204
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/jobs/batch-action`
- **Purpose**: Executes pause, resume, or delete across multiple selected jobs.
- **Request Body**:
  ```json
  {
    "job_ids": [101, 102],
    "action": "pause"
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "affected_count": 2
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/jobs/history`
- **Purpose**: Retrieves paginated list of completed/archived background jobs from `backgroundjobhistory`.
- **Query Parameters**:
  - `job_type` (string, optional): Filter by job type identifier.
  - `limit` (int, default `50`): Max results to return.
  - `offset` (int, default `0`): Rows to skip.
- **Response**:
  ```json
  {
    "success": true,
    "data": {
      "total": 120,
      "history": [
        {
          "id": 1,
          "job": "cleanup",
          "subject": "system",
          "task": "",
          "args": "",
          "date_created": "2026-11-15T00:00:00Z"
        }
      ]
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/jobs/history/clear`
- **Purpose**: Clears all records from `backgroundjobhistory`.
- **Response**:
  ```json
  {
    "success": true,
    "deleted_count": 120,
    "message": "Successfully cleared all 120 history records."
  }
  ```
- **Offline Capable**: Yes.

---

### 2.4 Entry Rules & URL Preview API (`/api/rules`, `/api/preview`)

#### `POST /api/rules/test`
- **Purpose**: Evaluates a given URL against registered EntryRules (`trigger_rule_url` regexes) and BlockEntry patterns to report blocking, trusting, auto-tagging, age limits, and the exact rules/block entries that affect the link.
- **Request Body**:
  ```json
  { "url": "https://old.reddit.com/r/python" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "url": "https://old.reddit.com/r/python",
    "cleaned_url": "https://old.reddit.com/r/python",
    "is_blocked": false,
    "is_blocked_by_rule": false,
    "is_blocked_by_block_entry": false,
    "is_trusted": true,
    "auto_tags": ["reddit", "social"],
    "age_limit": 0,
    "matched_rule_id": 4,
    "rule_name": "Reddit Community Rule",
    "matching_rules": [
      {
        "id": 4,
        "rule_name": "Reddit Community Rule",
        "priority": 1,
        "enabled": true,
        "block": false,
        "trust": true,
        "auto_tag": "reddit, social",
        "apply_age_limit": 0,
        "matched_pattern": ".*reddit\\.com.*",
        "actions_summary": "Trust link; Add tags: reddit, social"
      }
    ],
    "matching_block_entries": [],
    "verdict": "Allowed (trusted; tags: reddit, social)"
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/preview/inspect`
- **Purpose**: Dynamically resolves preview metadata for a URL via `webtools_service.py` (`WebToolsWrapper`: title, description, thumbnail, author, language, publication date, status code, feed entries, and content links), checks if blocked by entry rules or block entries, and detects YouTube/media embeds.
- **Request Body**:
  ```json
  { "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "canonical_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "is_blocked": false,
    "is_blocked_by_rule": false,
    "is_blocked_by_block_entry": false,
    "blocking_rule": null,
    "blocking_block_entry": null,
    "media_type": "video",
    "embed_url": "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
    "title": "Rick Astley - Never Gonna Give You Up",
    "description": "The official video for Never Gonna Give You Up...",
    "author": "RickAstleyVEVO",
    "language": "en",
    "album": null,
    "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
    "status_code": 200,
    "date_published": "2009-10-25T06:57:33Z",
    "entries": [],
    "content_links": [],
    "social": {}
  }
  ```
- **Offline Capable**: Partially (local rule check works offline; metadata extraction requires internet or local BaseUrl reachability).

---

### 2.5 Database & Storage API (`/api/database`)

#### `GET /api/database/stats`
- **Purpose**: Retrieves table row counts and file size statistics.
- **Response**:
  ```json
  {
    "success": true,
    "database_file": "data/table.db",
    "file_size_bytes": 81641472,
    "tables": {
      "linkdatamodel": 47915,
      "sourcedatamodel": 3221,
      "entrycompactedtags": 8839,
      "usertags": 3848,
      "configurationentry": 1,
      "searchhistory": 0,
      "entryvisithistory": 0,
      "readlater": 0
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-search-history`
- **Purpose**: Truncates `searchhistory` table.
- **Response**:
  ```json
  { "success": true, "message": "Search history cleared." }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-visited`
- **Purpose**: Truncates `entryvisithistory` table.
- **Response**:
  ```json
  { "success": true, "message": "Visit history cleared." }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-read-later`
- **Purpose**: Truncates `readlater` table.
- **Response**:
  ```json
  { "success": true, "message": "Read later list cleared." }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-social-data`
- **Purpose**: Truncates `socialdata` table.
- **Response**:
  ```json
  { "success": true, "message": "Social data cleared." }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-sources`
- **Purpose**: Truncates all source-related tables: `sourcedatamodel`, `sourceoperationaldata`, `sourcecategories`, and `sourcesubcategories`. Entries in `linkdatamodel` are unlinked (source_id set to NULL) but not deleted.
- **Response**:
  ```json
  {
    "success": true,
    "message": "All source data cleared.",
    "deleted_count": 47,
    "deleted_counts": {
      "sourcedatamodel": 5,
      "sourceoperationaldata": 5,
      "sourcecategories": 1,
      "sourcesubcategories": 36
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/clear-links`
- **Purpose**: Truncates `linkdatamodel` and all dependent tables (`entrycompactedtags`, `compactedtags`, `socialdata`, `readlater`, `entryvisithistory`, `entrytransitionhistory`, `usertags`, `userbookmarks`, `uservotes`, etc.). Resets source entry counters in `sourceoperationaldata`.
- **Response**:
  ```json
  {
    "success": true,
    "message": "All links and dependent data cleared.",
    "deleted_count": 128,
    "deleted_counts": {
      "linkdatamodel": 50,
      "entrycompactedtags": 35,
      "compactedtags": 12,
      "socialdata": 20,
      "readlater": 5,
      "entryvisithistory": 6
    }
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/database/tables`
- **Purpose**: Dynamically inspects and lists all available database tables with row counts.
- **Response**:
  ```json
  {
    "success": true,
    "tables": [
      { "name": "linkdatamodel", "row_count": 1420 },
      { "name": "sourcedatamodel", "row_count": 12 }
    ]
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/database/tables/<table_name>/columns`
- **Purpose**: Dynamically returns column definitions, data types, nullability, and current default values for a table.
- **Response**:
  ```json
  {
    "success": true,
    "table": "linkdatamodel",
    "columns": [
      { "name": "id", "type": "INTEGER", "primary_key": true, "nullable": false, "default": null },
      { "name": "page_rating_votes", "type": "INTEGER", "primary_key": false, "nullable": true, "default": "0" }
    ]
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/alter-column-default`
- **Purpose**: Updates column default value and optionally backfills existing NULL rows.
- **Request Body**:
  ```json
  {
    "table": "linkdatamodel",
    "column": "page_rating_votes",
    "default_value": "0",
    "backfill_existing": true
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Default value for column 'page_rating_votes' in table 'linkdatamodel' updated.",
    "backfilled_count": 42
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/database/replace-from-url`
- **Purpose**: Downloads a remote SQLite database file from a URL, validates integrity, and atomically swaps it with the current active database.
- **Request Body**:
  ```json
  { "remote_url": "https://example.com/backups/feed_archive.db" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Database downloaded, verified, and replaced successfully."
  }
  ```
- **Offline Capable**: No (requires internet).

---

### 2.6 Configuration API (`/api/config`)

#### `GET /api/config/features` (or `/api/config/enable`)
- **Purpose**: Retrieves all `enable_*` feature flags (`enable_background_jobs`, `enable_social_data`, `enable_crawling`, etc.) and their current boolean states.
- **Response**:
  ```json
  {
    "success": true,
    "features": {
      "enable_background_jobs": true,
      "enable_social_data": true,
      "enable_crawling": false,
      "enable_link_archiving": false,
      "enable_source_archiving": false,
      "enable_keyword_support": false,
      "enable_domain_support": false,
      "enable_file_support": false
    }
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/config/enable/<feature>`
- **Purpose**: Retrieves the boolean state of a specific feature flag. Feature name can be passed with or without `enable_` prefix (e.g. `background_jobs`, `enable_crawling`).
- **Response**:
  ```json
  { "success": true, "feature": "enable_background_jobs", "enabled": true }
  ```
- **Offline Capable**: Yes.

#### `POST /api/config/enable/<feature>`
- **Purpose**: Enables, disables, or toggles an `enable_*` feature flag. If `enabled` boolean is omitted in request body, toggles the current state.
- **Request Body** (optional):
  ```json
  { "enabled": true }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "feature": "enable_background_jobs",
    "enabled": true,
    "message": "Feature 'enable_background_jobs' updated to True."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/config/enable-background-jobs`
- **Purpose**: Convenience endpoint to set or toggle `enable_background_jobs`.
- **Offline Capable**: Yes.

#### `POST /api/config/enable-social-data`
- **Purpose**: Convenience endpoint to set or toggle `enable_social_data`.
- **Offline Capable**: Yes.

#### `POST /api/config/enable-crawling`
- **Purpose**: Convenience endpoint to set or toggle `enable_crawling`.
- **Offline Capable**: Yes.

---

### 2.6.1 User Configuration API (`/api/user-config`)

#### `GET /api/user-config`
- **Purpose**: Retrieves the default user's `UserConfig` display and pagination settings as JSON.
- **Response**:
  ```json
  { "success": true, "user_config": { "display_style": "style-dark", "display_type": "gallery", "links_per_page": 25 } }
  ```
- **Offline Capable**: Yes.

#### `POST /api/user-config/style`
- **Purpose**: Quickly switches display style theme (`style-light` / `style-dark`).
- **Request Body**:
  ```json
  { "display_style": "style-dark" }
  ```
- **Response**:
  ```json
  { "success": true, "display_style": "style-dark" }
  ```
- **Offline Capable**: Yes.

#### `POST /api/user-config/display-type`
- **Purpose**: Switches entry layout type (`standard`, `gallery`, `search-engine`, `content-centric`, `compact`, `links-only`).
- **Request Body**:
  ```json
  { "display_type": "gallery" }
  ```
- **Response**:
  ```json
  { "success": true, "display_type": "gallery" }
  ```
- **Offline Capable**: Yes.

#### `POST /api/user-config/preset`
- **Purpose**: Applies a predefined UI preset (`gallery`, `search-engine`, `news`).
- **Request Body**:
  ```json
  { "preset": "gallery" }
  ```
- **Offline Capable**: Yes.

#### `POST /api/user-config/update`
- **Purpose**: Updates arbitrary `UserConfig` fields via JSON or form payload.
- **Offline Capable**: Yes.

#### `POST /api/user-config/reset`
- **Purpose**: Resets all `UserConfig` display and pagination options to YAFR defaults.
- **Offline Capable**: Yes.

---

### 2.7 SearchView API (`/api/search-views`)

#### `GET /api/search-views`
- **Purpose**: Lists all configured search views ordered by priority.
- **Response**:
  ```json
  {
    "success": true,
    "count": 2,
    "search_views": [
      {
        "id": 1,
        "name": "Default",
        "default": true,
        "priority": 1,
        "filter_statement": "",
        "order_by": "-date_published, -page_rating, link"
      }
    ]
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/search-views/<int:id>`
- **Purpose**: Retrieves a specific search view by ID.
- **Response**:
  ```json
  {
    "success": true,
    "search_view": {
      "id": 1,
      "name": "Default",
      "default": true,
      "priority": 1,
      "filter_statement": "",
      "order_by": "-date_published, -page_rating, link"
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/search-views`
- **Purpose**: Creates a new search view. Supported fields: `name`, `default`, `priority`, `filter_statement`, `order_by` (e.g. `-date_dead_since, -date_published`).
- **Request Body**:
  ```json
  {
    "name": "Bookmarks by creation",
    "default": false,
    "priority": 5,
    "filter_statement": "bookmarked=True",
    "order_by": "-date_created, link"
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Search view created successfully.",
    "search_view": {
      "id": 2,
      "name": "Bookmarks by creation",
      "default": false,
      "priority": 5,
      "filter_statement": "bookmarked=True",
      "order_by": "-date_created, link"
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/search-views/<int:id>` (or `PUT`)
- **Purpose**: Modifies an existing search view.
- **Request Body**:
  ```json
  {
    "priority": 3,
    "filter_statement": "tag=python"
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Search view updated successfully.",
    "search_view": {
      "id": 2,
      "name": "Bookmarks by creation",
      "default": false,
      "priority": 3,
      "filter_statement": "tag=python",
      "order_by": "-date_created, link"
    }
  }
  ```
- **Offline Capable**: Yes.

#### `DELETE /api/search-views/<int:id>`
- **Purpose**: Deletes a search view.
- **Response**:
  ```json
  {
    "success": true,
    "deleted_id": 2,
    "message": "Search view deleted successfully."
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/search-views/<int:id>/set-default`
- **Purpose**: Sets the specified search view as default and clears default flag from other views.
- **Response**:
  ```json
  {
    "success": true,
    "message": "Search view 'Bookmarks by creation' set as default."
  }
  ```
- **Offline Capable**: Yes.

---

### 2.8 System Status API (`/api/status`)

#### `GET /api/status`
- **Purpose**: System status endpoint returning JSON component indications (`indications`, including UI visibility booleans and health) and quantitative badge counts (`badges`).
- **Response**:
  ```json
  {
    "success": true,
    "indications": {
      "worker": {
        "visible": true,
        "active": true,
        "message": "Worker is active and ok (last heartbeat 42.1s ago)."
      },
      "webtools": {
        "visible": true,
        "ok": true
      },
      "database": {
        "ok": true
      },
      "sources": {
        "ok": true
      },
      "jobs": {
        "ok": true
      }
    },
    "worker": {
      "visible": true,
      "is_active": true,
      "status": true,
      "status_label": "active",
      "last_written": "2026-10-18T18:05:00+00:00",
      "age_seconds": 42.1,
      "age_minutes": 0.7,
      "thread_id": "140234567890",
      "check_type": "worker",
      "message": "Worker is active and ok (last heartbeat 42.1s ago).",
      "max_age_seconds": 600
    },
    "badges": {
      "sources_outdated": 0,
      "sources_errors": 0,
      "jobs_errors": 0
    }
  }
  ```
- **Offline Capable**: Yes.

#### `GET /api/status/worker`
- **Purpose**: Reports background worker liveness by reading the `systemoperation` table and checking `enable_background_jobs` on `configurationentry`. Returns visibility (`visible`), status label, and heartbeat details. If background jobs are disabled in configuration, `visible` is `false`, and worker health/dead flags are omitted. If `visible` is `true`, `is_active` indicates whether the worker is alive or dead.
- **Response (active)**:
  ```json
  {
    "visible": true,
    "is_active": true,
    "status": true,
    "status_label": "active",
    "last_written": "2026-10-18T18:05:00+00:00",
    "age_seconds": 42.1,
    "age_minutes": 0.7,
    "thread_id": "140234567890",
    "check_type": "worker",
    "message": "Worker is active and ok (last heartbeat 42.1s ago).",
    "max_age_seconds": 600
  }
  ```
- **Response (dead)**:
  ```json
  {
    "visible": true,
    "is_active": false,
    "status": false,
    "status_label": "dead",
    "last_written": "2026-10-18T17:50:00+00:00",
    "age_seconds": 930.5,
    "age_minutes": 15.5,
    "thread_id": "140234567890",
    "check_type": "worker",
    "message": "Worker heartbeat is older than 10 minutes (15.5 min ago, limit: 10 min). Worker is dead.",
    "max_age_seconds": 600
  }
  ```
- **Response (disabled - background jobs disabled in configurationentry)**:
  ```json
  {
    "visible": false,
    "is_active": false,
    "status": false,
    "status_label": "disabled",
    "last_written": null,
    "age_seconds": null,
    "age_minutes": null,
    "thread_id": "",
    "check_type": "worker",
    "message": "Background jobs are disabled in configuration.",
    "max_age_seconds": 600
  }
  ```
- **Offline Capable**: Yes.

### 2.9 Application Logs API (`/api/logs`)

#### `GET /api/logs`
- **Purpose**: Returns paginated log entries as JSON with optional minimum severity filtering.
- **Query Parameters**:
  - `level` (int, optional): Minimum severity filter (10, 20, 25, 30, 40, 50).
  - `limit` (int, default `50`): Max entries per page.
  - `offset` (int, default `0`): Pagination offset.
- **Response**:
  ```json
  {
    "success": true,
    "data": {
      "logs": [
        {
          "id": 1,
          "info_text": "Source fetch completed",
          "detail_text": "Parsed 12 entries",
          "level": 25,
          "level_name": "NOTIFICATION",
          "date": "2026-11-15T10:00:00"
        }
      ],
      "total": 1
    }
  }
  ```
- **Offline Capable**: Yes.

#### `DELETE /api/logs/<int:log_id>`
- **Purpose**: Deletes an individual log entry by primary key ID.
- **Response**:
  ```json
  {
    "success": true,
    "message": "Log entry deleted"
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/logs/batch-delete`
- **Purpose**: Deletes multiple log entries by list of IDs.
- **Request Body**:
  ```json
  {
    "ids": [1, 2, 3]
  }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Deleted 3 log entries",
    "data": {
      "deleted_count": 3
    }
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/logs/clear`
- **Purpose**: Clears log entries from the `applogging` table. Supports clearing all entries or selectively clearing only entries of a specified severity level (e.g., INFO, DEBUG, or ERROR).
- **Request Parameters / Body (optional)**:
  - `level` (string or int, optional): Severity level to clear (e.g. `"info"`, `"debug"`, `"error"`, `"errors"`, `20`, `40`). If omitted or `"all"`, clears all log entries.
- **Request Body Example**:
  ```json
  { "level": "error" }
  ```
- **Response**:
  ```json
  {
    "success": true,
    "message": "Cleared 4 ERROR log entries",
    "data": {
      "deleted_count": 4,
      "level": 40
    }
  }
  ```
- **Offline Capable**: Yes.

---

### 2.10 Import API (`/api/import`)

#### `POST /api/import/validate-path`
- **Purpose**: Checks whether a specified host filesystem file or directory path exists, is readable, and detects available data files.
- **Request Parameters / Body**:
  - `path` (string, required): Absolute or relative filesystem path on host machine.
- **Request Body Example**:
  ```json
  {
    "path": "/home/hunter/archive/data"
  }
  ```
- **Response**:
  ```json
  {
    "ok": true,
    "path": "/home/hunter/archive/data",
    "is_dir": true,
    "file_count": 8,
    "detected_type": "json"
  }
  ```
- **Error Response (400)**:
  ```json
  {
    "ok": false,
    "error": "Path does not exist on host filesystem"
  }
  ```
- **Offline Capable**: Yes.

#### `POST /api/import/enqueue`
- **Purpose**: Enqueues an asynchronous `import-from-files` background job in `backgroundjob` to process selected files or directory.
- **Request Parameters / Body**:
  - `path` (string, required): Validated host file or directory path.
  - `target` (string, optional, default `"auto"`): Target model (`"auto"`, `"links"`, or `"sources"`).
  - `conflict_strategy` (string, optional, default `"skip"`): Conflict policy for existing items (`"skip"`).
- **Request Body Example**:
  ```json
  {
    "path": "/home/hunter/archive/links.json",
    "target": "links",
    "conflict_strategy": "skip"
  }
  ```
- **Response**:
  ```json
  {
    "ok": true,
    "job_id": 42,
    "job_type": "import-from-files",
    "message": "Import job enqueued successfully"
  }
  ```
- **Error Response (400)**:
  ```json
  {
    "ok": false,
    "error": "Invalid target model or path does not exist"
  }
  ```
- **Offline Capable**: Yes.

---

### 2.11 Export View & API (`/export`, `/api/export`)

#### `GET /export`
- **Purpose**: Renders **ExportView** for managing `DataExport` profiles and browsing/downloading files inside `Config.get_export_dir()`.
- **Offline Capable**: Yes.

#### `GET /api/export/configs`
- **Purpose**: Lists all `DataExport` configuration profiles.
- **Offline Capable**: Yes.

#### `POST /api/export/configs`
- **Purpose**: Creates a new `DataExport` profile.
- **Request Parameters / Body**:
  - `local_path` (string, optional, default `""`): Subdirectory relative to `Config.get_export_dir()`.
  - `remote_path` (string, optional, default `""`): Optional remote/git repository URL (stored on profile for future remote export).
  - `export_type` (string, optional, default `"local"`): Supported: `"local"`.
  - `export_data` (string, optional, default `"notime"`): Organization mode:
    - `"notime"`: writes `entries.json` directly into `local_path`.
    - `"yearly"`: writes `YYYY/entries.json` (or `unknown/entries.json`).
    - `"daily"`: writes `YYYY/MM/YYYY-MM-DD/entries.json` (or `unknown/entries.json`).
  - `export_time` (string, optional): Daily UTC schedule in `HH:MM` or `HH:MM:SS` format.
  - `enabled`, `export_entries`, `export_entries_bookmarks`, `export_entries_permanents`, `format_json` (booleans).
- **Offline Capable**: Yes.

#### `PUT /api/export/configs/<int:config_id>`
- **Purpose**: Updates an existing `DataExport` profile (supports partial updates of the same fields as `POST /api/export/configs`).
- **Offline Capable**: Yes.

#### `DELETE /api/export/configs/<int:config_id>`
- **Purpose**: Deletes a `DataExport` profile.
- **Offline Capable**: Yes.

#### `POST /api/export/enqueue`
- **Purpose**: Enqueues `JOB_DATA_EXPORT` (`data-export`) for a specific `config_id` or all enabled profiles when `config_id` is omitted.
- **Offline Capable**: Yes.

#### `GET /api/export/files`
- **Purpose**: Lists directories and files under `Config.get_export_dir()`.
- **Offline Capable**: Yes.

#### `GET /api/export/download/<path:filepath>`
- **Purpose**: Downloads an exported file strictly within `Config.get_export_dir()`.
- **Offline Capable**: Yes.


