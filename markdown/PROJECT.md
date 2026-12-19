# PROJECT

 - The primary function of the application is searching.
 - The application searches local SQLite database
 - Search results contain links to web pages.
 - The application does not require an internet connection to search local databases.
 - Internet access is required when fetching databases, sources, or web pages.
 - This instruction should contain brief statements.
 - Do not run unit tests before making changes. You can run them after changes have been done
 - Though database supports Users table, we use only one user

A database is a searchable collection of entries.
 - Active database file: `data/table.db` (used for local testing and development).
 - It is a HTML self-hosted app
 - do not run tests before starting work on a feature. Run it after feature is implemented

This project provides Makefile that provides rules to start app, and start worker.
Provide docker script?
I have many instances of app in mind. Running app on a different port should be relatively easy.
It should listen to connections from LAN

 - App can be started with 'make run'
 - Tests can be started with 'make test'

# Files
Files describing project (located in `markdown/`):
 - markdown/ARCHITECTURE.md - system architecture and subsystem interactions
 - markdown/DECISIONS.md - permanent project decisions
 - markdown/DIAGRAMS.md - flow and architecture diagrams
 - markdown/FILES.md - repository layout and module responsibilities
 - markdown/UI.md - UI rules, views, screen specifications, and status badges
 - markdown/URLS.md - HTML route and JSON API endpoint matrix
 - markdown/BUGS.md - known bugs to solve
 - markdown/TODO.md - identified work left to do
 - markdown/DECISIONS.md - describes permament decisions about project

# Data
 - webtoolkit for network communication https://github.com/rumca-js/webtoolkit

# SQLite data model

 - The SQLite data model is defined by linkarchivetools.
 - The authoritative model definition is: https://github.com/rumca-js/linkarchivetools/blob/main/linkarchivetools/model/definitions.py

Naming vs Table names
 - Entries - linkdatamodel
 - Sources - sourcedatamodel
 - Configuration - configurationentry
 - Visited Entries History - entryvisithistory
 - Entry Transitions History - entrytransitionhistory
 - SearchHistory - search history
 - Read Later - readlater
 - Credentials - credentials (used for email source type)
 - AppLogging - applogging (logs). Follows logging levels: DEBUG, INFO, NOTIFICATION, WARNING, ERROR, CRITICAL defined centrally in LoggingRepository (single source of truth for level constants, name mappings, and string alias parsing). AppLoggingHandler routes NOTIFICATION and above to applogging table.
 - SearchView, or Filters - searchview
 - Block Entry Lists - blockentrylist
 - Block Entries - blockentry
 - Gateways - gateway (SQLAlchemy model defined by `linkarchivetools.model.definitions.Gateway`; YAFR repository supplies gateway type constants, seed data, and queries)
 - The worker seeds default gateways at startup only when `ConfigurationEntry.enable_gateways` is enabled and the gateway table is empty. The repository does not populate data by itself.
 - Users can manage the gateway set in the active database. Reset restores the built-in default gateways; startup seeding remains limited to an enabled gateway feature and an empty gateway table.

linkdatamodel table dependencies:
 - linkdatamodel.id = entrycompactedtags.entry_id
 - linkdatamodel.id = socialdata.entry_id
 - linkdatamodel.source_id = sources.id
 - linkdatamodel.id = readlater.entry_id
 - linkdatamodel.id = entryvisithistory.entry_id

source table dependencies:
 - sourcedatamodel.id = sourceoperationaldata.source_id

linkarchivetools business classes (controllers) vs tables. You may propose changes to these classes
 - Entries - linkarchivetools
 - EntryTags - tags logic
 - Sources - sourcedatamodel
 - SourceData - sourceoperationaldata
 - AppLogging - applogging
 - SearchView - searchview
 - CheckLater - readlater
 - BackgroundJob - backgroundjob
 - ConfigurationEntry - configurationentry

Should be written in a such way, so it would be easily changed in code from SQlite table to Parquet, or other engines.

# Browsing
 - Every entry visit is recorded (if configured so).
 - Visit information is stored in the UserEntryVisitHistory SQLite table (`entryvisithistory`).
 - The application can display the user's visited entries.
 - The application can clear the user's visit history.
 - Entries can be saved to read later, stored in the `readlater` SQLite table.
 - The application can display and clear the user's read later entries.
 - When EntryDetailScreen is visited, it contains pane below to which entries user transitions to.
 - Entry transitions are maintained by UserEntryTransitionHistory SQLite table (`entrytransitionhistory`).

## Sources refresh
 - disabled sources should be skipped
 - sources that were fetched earlier than hour since source.date\_fetch should be skipped
 - should use order of sources by last fetched (or that never have been fetched)
 - should change date\_fetch, but only after attempt to read source has been made
 - if database is change, the worker should not process any older data for previous database
 - source type normalization: before actual processing of a source, its source_type is validated and corrected (e.g. 'email' to 'EMAIL', 'parse' to 'PARSE'). If source_type is not set, empty, or invalid, it is set to SOURCE_TYPE_RSS ('RSS'). The corrected type is saved to the database.
 - source.SourceOperationalDataRepository has page_hash (entire source hash), and body_hash (body, or entries hash). If it is not different than previous one, you can skip refresh, and mark as read
 - SourceOperationalDataRepository stores the amount of source entries, consecutive_errors contain the amount of consecutive errors. Is cleared when valid response is received.
 - source is marked as read when it's response is valid, if it is not consecutive errors counter is incremented
 - all links from sources (or from jobs) should pass through some EntryLinkBuilder
 - each entry inherits some properties of source (if source property is defined). language, age. if source.auto_tag is defined it should also add said tags
 - when `ConfigurationEntry.remove_unlisted_entries` is enabled, source processing (`JOB_PROCESS_SOURCE` in `source_jobs.py` / `SourceService`) removes existing entries associated with the source (`LinkDataModel.source_id`) that are no longer present in the fetched feed entries, respecting protection switches (`allow_remove_permanent_entries`, `allow_remove_bookmarked_entries`, `allow_remove_votes_entries`).

## Entry creation
 - it shall check ConfigurationEntry if link of this type is accepted or not. ConfigurationEntry has fields to accept_domain_links, etc. It should also check entry rules, if are blocking entries
 - when inserting check if link already exist (exact check)
 - when inserting check if https:// exists, or non-www, and try to add it
 - what about github where users or repositories can have different casing?

# Jobs
 - Background task / worker script processes jobs sequentially from `backgroundjob` ordered by priority.
 - some additional information can be passed as args, as JSON
 - when checking if links, or sources are outdated - put only one job into the queue. We will mitigate starvation that way
 - Identifies job types based on `linkarchivetools.BackgroundJob`:
   - `JOB_PROCESS_SOURCE = "process-source"`: Fetches feeds/sources, checks content hashes, parses entries, and persists new links.
      if user clicks fetch / update, the source should be fetched, 
   - `JOB_LINK_UPDATE_DATA = "link-update-data"`: Refreshes properties from `BaseUrl`/`RemoteUrl` via `WebToolsWrapper`: title, description, thumbnail, date_published, author, album, language, HTTP status_code. Only updates properties when valid. Updates `date_update_last` to 'now'. If link is not valid, sets `date_dead_since`; if valid, clears it. If link is blocked by entry rules, it is removed. Automatically enqueues `JOB_LINK_DOWNLOAD_SOCIAL`.
   - `JOB_LINK_DOWNLOAD_SOCIAL = "link-download-social"`: Downloads social metadata (`url.get_social_properties`) and updates ratings and visit counters.
   - `JOB_CLEANUP = "cleanup"`: Enforces storage quotas and retention limits. Removes entries older than `days_to_remove_links` or dead longer than `days_to_remove_stale_entries` (skips removal when the respective property is 0). Respects `ConfigurationEntry` switches (`allow_remove_permanent_entries`, `allow_remove_bookmarked_entries`, `allow_remove_votes_entries` with `remove_entry_vote_threshold`); protected entries are excluded from removal. Once a day checked via `BackgroundJobHistory`; if not performed today, enqueues cleanup job.
   - `JOB_IMPORT_FROM_FILES = "import-from-files"`: Ingests data files or directories from host paths into `linkdatamodel` or `sourcedatamodel`. Implements duplicate skipping policy to preserve existing records without overwriting.
 - Direct WebToolkit Metadata Extraction: `webtoolkit` (`BaseUrl` or `RemoteUrl`) was introduced to provide parsing and reading of titles, descriptions, date_published, author, etc. Do not fall back on response, nor use beautiful soup. Either BaseUrl/RemoteUrl works, or not.
 - Job handlers return information whether a job should be consumed (`consume: bool`).
 - If a job is not successful, it is repeated up to 3 times. After that time, if `consume` is True, the job is consumed (archived to history and removed from queue) instead of being left paused/disabled in the queue.
 - If WebToolsWrapper response is not valid (failed fetch or HTTP error status), `ConnectionError` is not raised; the job returns an error with `consume: True`. After 3 retries, the job is consumed (archived to history and removed from queue).
 - `web_client.is_active()` does not affect job processing directly. If WebTools is not active (offline/unreachable), `JobExecutor` stops/pauses job processing until WebTools becomes active again, keeping pending jobs in the queue.
 - Outdated source enqueueing checks only enabled pending `process-source` jobs, preventing failed or disabled jobs from blocking new jobs.
 - When there are no jobs in the queue, the worker decides what should be done next:
   - Checks how many sources to fetch (outdated sources exceeding refresh period), adds `process-source` jobs into the queue, and processes them.
   - Checks how many entries to update: `ConfigurationEntry.number_of_update_entries` is used to identify how many update jobs can be added if no job is in queue. Candidate entries are selected ordered by oldest `date_update_last` (`nullsfirst`), and up to `number_of_update_entries` `link-update-data` jobs are enqueued and processed.
   - The update process updates `date_update_last` to 'now'.
 - Job processing is executed as a background worker runner (`JobExecutor` / worker loop).

# Databases management
It should be possible to download a new database .db file from the internet, or elsewhere.

# Code Requirements
 - prefer having small server functions that returns JSON data.
    -- for example /api/source-disable/123 should disable source 123, and provide JSON response
 - provide interactive UI, that fetches data when necessary
 - use bootstrap 5, you can use javascript, jQuery
 - create a javascript libraries that handles code that could be reused between views (escapeHtml, etc)
 - pages should be quite responsive. Not all page contents need to be refreshed when action is performed, some sections can be fetched as needed
 - prefer using css files for styles
 - when removing rows remember to remove rows that depend on it. For example some tables depend on linkdatamodel entries
 - Use small functions.
 - Keep classes small and focused.
 - Divide functionality into small files.
 - Give each class a clear responsibility.
 - Avoid duplicating database access logic.
 - Keep UI code separate from database and networking code.
 - Use repositories for database access.
 - Use appropriate abstractions for downloading files and fetching web pages.
 - Provide API documentation using Doxygen-style comments.
 - Document public classes.
 - Document public methods.
 - Document non-obvious implementation decisions.
 - Use descriptive names for classes, methods, and variables.
 - Prefer simple implementations over unnecessary abstractions.
 - Prefer simiplicity of calls and structure
 - When handling SQLite tables, then apply some storage limits. For example, we may store history of user searches. Do not allow for infinite growth, but allow only a fixed amount of entries to be added. New entries replace old ones. One exception is Entries. There is no limit for them
 - when creating views check if url can be accessed. Even if we don't have yet any 'permissions' we will be able to addd it later
 - consider batch operations to obtain data. There can be many rows in link database.
 - make test runs and check tests. you can run differently to use less verbose output
 - make reformat runs python black to format lines

# General Requirements
 - The application must remain usable when the device is offline.
 - use reasonable directory structure. UI elements, or components should have their directories, controller logic should be separated, model, etc.
 - Network operations must not block the UI thread.
 - Network failures must be handled gracefully.
 - Use webtoolkit.BaseUrl or webtoolkit.RemoteUrl to read links, RSS sources, parse sources. webtoolkit was introduced to provide parsing and reading of titles, descriptions, date_published, author, etc. Do not fall back on response, nor to use beautiful soup. Either BaseUrl/RemoteUrl works, or not.
 - Database failures must be reported to the user (eg. SQLite errors).
 - Long-running operations must expose their current state.
 - Destructive operations must require user confirmation.
 - The application must preserve locally available databases when network operations fail.
 - The application must not modify a local database unless the user explicitly requests an update or refresh.
 - If a modification control cannot be hidden, it must be disabled.
 - if network is disabled network related widgets, like buttons should be not visible
