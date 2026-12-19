# UI

 - validate input links.
 - link should not contain white spaces at start/end. Trim them on input
 - Propose clickable suggestions that replaces input
 - webtoolkit.UrlLocation().get_clean() returns cleaned version of link (proposition to the user)
 - link should not have trailing / character (propose version without it)
 - propose link version without www if it has in it (e.g. https://www.example.com -> https://example.com)
 - propose HTTPS link version if http is used
 - if it is not web link webtoolkit.UrlLocation().is_web_link() display error
 - if ConfigurationEntry does not allow specific type of of link display error, but allow such links to be inserte by
  the user
 - the system should not add link that is not accepted by ConfigurationEntry.accept* fields (accept_domain_link, accept_non_domain_links, etc)
 - should apply for entry inserts or source inserts
 - each view should provide title. Entry detail should display title, source detail should display title. Lists should display list title, with search words (if there are any)
 - preferably views should have one place with autofocus. Search views on search input

 - Any input should be limited. Do not allow infinite amount of inputs. For example entries can be inserted by a textfield, but only allow 200 to ba added by one field at a time
 - Link addition UI provides a quick modal from navbar and EntriesListView with live validation, clickable proposition buttons, and a batch ingestion tab for up to 200 URLs. Modal link inputs (Quick Add single/batch and Sources batch add modal) support autofocus.

# Views
 - EntriesListView - default 'search' google like view
 - EntryDetailView - view showing only one result (entry), similar to YouTube video preview
 - EntryEditScreen - Adds or edits an entry.
 - SourcesListView - view showing sources (RSS channels, etc.)
 - SourceListView - shows one source information
 - SourceRssEditScreen - Edits source
 - SourceEmailEditScreen - Edits source
 - SourceParseEditScreen - Edits source
 - CredentialsScreen - displays credentials information
 - JobsView - view showing jobs
 - LogsView - view showing AppLogging entries. There should be a limit to number of logs. Maybe up to 2000? Provides checkboxes on each log entry with ability to batch delete selected entries, as well as clearing all logs or selectively clearing logs of a particular severity level (e.g. DEBUG, INFO, NOTIFICATION, WARNING, ERROR, CRITICAL).
 - EntryRulesScreen - Displays and configures entry rules.
 - BlockEntriesScreen - Displays and manages individual BlockEntry records with pagination and search (keeps EntryRulesScreen responsive with large block lists).
 - BlockListsScreen - Displays and manages BlockEntryList plain text block lists.
 - AboutScreen - Shows information about the application.
 - UrlPreview (`/preview`) - shows dynamic preview for a link. Link can be passed via `?url=` from other places in the software or entered via search input.
    - dynamically extracts metadata using `webtools_service.py` (`WebToolsWrapper`): title, description, thumbnail, author, language, publication date, HTTP status code, media embed (e.g. YouTube), feed entries (`get_entries()`), content links (`get_content_links()`), and social properties.
    - evaluates whether the link is blocked by EntryRules or BlockEntry patterns, indicating the blocking rule or block entry.
    - provides action buttons to add the URL as a link entry, add as a feed source, or test against entry rules.
 - DatabaseView - shows database information
 - StatusView - shows status of app, if background task reading jobs is working
 - ConfigurationView - allows user to change configurationentry properties (display style)
 - ExportView (`/export`) - provides ability to manage `DataExport` profiles and browse/download exported files sandboxed under `Config.get_export_dir()` (`YAFR_EXPORT_DIR`).
   - Currently supports local JSON entry exports (`export_type="local"`, `format_json=True`, `export_entries=True`) with optional `export_entries_bookmarks` / `export_entries_permanents` filters, daily UTC scheduling (`export_time`), and `remote_path` configuration (stored on the profile for future remote/git export workflows).
   - Organization modes (`export_data`) are implemented by dedicated `JsonEntryExporter` subclasses in `linkarchivetools.model.dataexport` (`DataExportService`):
     - `notime` (`NotimeJsonEntryExporter`): writes `entries.json` directly into the configured `local_path` directory.
     - `yearly` (`YearlyJsonEntryExporter`): groups entries into per-year directories (`YYYY/entries.json`, or `unknown/entries.json`).
     - `daily` (`DailyJsonEntryExporter`): groups entries into nested `YYYY/MM/YYYY-MM-DD/entries.json` directories (or `unknown/entries.json`), allowing `yearly` and `daily` exports to share a directory.
 - ImportView (`/import`) - provides ability to import data from host filesystem files or directories. Users select a host file or directory path, choose a target data model (`auto`, `links` into `linkdatamodel`, `sources` into `sourcedatamodel`), and submit to enqueue an asynchronous background job (`JOB_IMPORT_FROM_FILES`). Supports JSON imports initially with an extensible architecture for OPML and plain link lists. Automatically skips existing duplicates to protect curated metadata.
 - provide ability to add/edit search views
 - GatewaysEditView - manages gateways displayed in the gateway directory on EntriesListView. Users can add gateways, remove existing gateways, or reset the active database's gateway set to the built-in defaults. Changes are saved to the active database and become visible in the directory.

# Status, Indications, and Badges
 - The status API endpoint (`/api/status`) returns JSON describing operational health and UI indications (`indications`) and quantitative badges (`badges`).
 - Configuration settings are not status flags; if a configuration setting affects whether a UI portion is displayed, the indication provides a `visible` boolean:
   - `indications.worker`: contains `visible` boolean (based on `configurationentry.enable_background_jobs`). When `visible` is true, indicates `active` and `message`. When `visible` is false, UI worker badge is hidden and worker health flags are omitted.
   - `indications.webtools`: contains `visible` (configured) and `ok` (server online).
   - `indications.database`: contains `ok`.
   - `indications.sources`: contains `ok` (`sources_errors == 0`).
   - `indications.jobs`: contains `ok` (`jobs_errors == 0`).
 - Badges (`badges`) provide quantitative counts for pills:
   - `badges.sources_outdated`: count of outdated sources.
   - `badges.sources_errors`: count of sources with error status.
   - `badges.jobs_errors`: count of failed background jobs.
 - There might be additional /api/status endpoints/routes that provide additional data if required.

# JobsView
 - displays list of jobs
 - allows to create a job
 - user can select jobs to remove, or pause, or resume
 - user can clear all jobs or clear all erroneous jobs
 - allows viewing job history (completed/archived tasks from backgroundjobhistory) and clearing history
 - duplicate jobs with identical properties (job, subject, task, args) are not added to the queue
 - user should be able to select order of jobs (by enabled, date_created, errors)
 - user should be able to filter by type (infos, errors, warnings, etc)

# ConfigurationView
 - Display constants (DISPLAY_STYLE and DISPLAY_TYPE) and presets are defined by `linkarchivetools.model.configurationentry.ConfigurationEntryService`:
   - DISPLAY_STYLE_LIGHT = "style-light"
   - DISPLAY_STYLE_DARK = "style-dark"
   - DISPLAY_TYPE_STANDARD = "standard"
   - DISPLAY_TYPE_GALLERY = "gallery"
   - DISPLAY_TYPE_SEARCH_ENGINE = "search-engine"
   - DISPLAY_TYPE_CONTENT_CENTRIC = "content-centric"
   - DISPLAY_TYPE_ACCORDION = "accordion"
   - DISPLAY_TYPE_LINKS_ONLY = "links-only"
   - DISPLAY_TYPE_COMPACT = "compact"
   - CONFIGURATION_SEARCH_ENGINE = "Search Engine"
   - CONFIGURATION_GALLERY = "Gallery"
   - CONFIGURATION_NEWS = "News"

 click_behavior_modal_window is used to load a modal windoww for preview (for youtube etc.)

 - Configuration view should contain presets for type of initialization
 - should provide means to configure and view credentials
 - provides configuration controls for days_to_remove_links and days_to_remove_stale_entries (entry retention thresholds for daily cleanup), as well as switches for allow_remove_permanent_entries, allow_remove_bookmarked_entries, allow_remove_votes_entries, remove_entry_vote_threshold, and remove_unlisted_entries (removes source entries absent from latest feed fetch)

## EntriesListView
 - if user did not input anything the input text should be quite big, and in the middle. If user enters anything the search should be above
 - Provides search widget with text input
 - search history is stored in SearchHistory table, when user inputs search, this table data is used to help user select previous texts
 - Search widget has a clock-history button that opens a dropdown of retained distinct searches from SearchHistory (unfiltered). Clicking an item fills the search input and submits the search
 - Recent search history entries can be removed individually from the dropdown; the dropdown also supports clearing all search history.
 - As the user types in the search input, autocomplete suggestions are shown filtered by the current text (debounced, prefix match from SearchHistory)
 - Provides buttons: to add new entry, to mark all entries as read
 - Search widget has "Search" button and a button
 - provide "filters" selection to allow search only 'read later' entries
 Filters are read from SQLite table, but if it nos available by default by Date published filter should be used. Always some filter need to be applied
   -- "Visited" filter - entry results should visited entries
   -- "Read Later" filter - entry results should entries marked for read later
   -- "by Date published" - shows entries, but with this order applied (date_published)
   -- "by Votes" - shows entries, but with this order applied (page_rating_votes)
   -- "by Visits" - shows entries, but with this order applied (page_rating_visits)
 - Search supports advanced search capabilities (described later)
 - Search results support page navigation (or dynamic loading of next / prev elements)
 - Selecting an entry opens EntryDetailScreen.
 - should support selection of multiple entries, and perform actions on them (delete)
 - can support lazy loading (but does not have to) if we had many embedded youtube previews, etc
 - user should be able to change display style, or type from this place, or change if clicking on entry should lead into entry.link, or local preview, or if icons should be shown
 - user should be able to use batch operations on selected links: delete / bookmark / unbookmark / copy
 - user can copy links from the entry list to clipboard via a dedicated button

### EntryListItem - row in EntryListScreen
There are several list styles:
 - Gallery (emphasis on thumbnail, should look like YouTube or TikTok). If entry.thumbnail is not set, or empty, and source.favicon is not, then favicon should be displayed as small icon, just as for Standard display
 - Standard (similar to gallery, but thumbnail is smaller, and on the left, should remind Feed readers
 - Search engine (emphasis on title, and showing actual link. Should look like search engine results)
 - Conent centric - reddit-like. Shows more of description. Allows user to interact with entry, like set its properties.
 - Compact - high-density tabular view with metadata, icons, author/source, published date, votes, and quick action buttons.
 - Links only - shows only links without any additional data. One link - one line.

 Entry Item shall display:
 - entry.thumbnail or source.favicon
 - title (for safety we can display up to characters?)
 - date of publish
 - source.title
 - social data if it is defined for entry (views, followers_count, thumbs etc), and if configuration.enable\_social\_data is true
 - tags if it is defined for entry, in format #tag. These should be clickable, should lead into EntryListView with this tag
 - bookmark icon if bookmarked
 - skull indicator if dead
 - language if it is not empty, or not ""
 - should indicate via badge if entry.age is > 0 (age limited)

 If thumbnail is not available, then it should be skipped.
 - Visited entries apply configurable visit alpha.
 - Dead entries apply configurable dead alpha.
 - Bookmarked entries, or entries with votes do not apply alpha (remain fully opaque).

## Search
 - Search is performed against the selected database.
 - Pressing search without any textual input should work, then all entries should be returned using specified order
 - there should be help somewhere which instructs user about the available syntax
 - Implement search input translation layer. Search should also support following operators:
    -- "=" acts like LIKE Sql operator. E.g. title=youtube shall find all entries with youtube in title
    -- "==" expects right argument to match. E.g. title==youtube shall find all entries with title exactly as youtube
    -- ">", "<", ">=", "<=" comparison operators for numeric fields (e.g. page_rating_votes > 0, votes >= 10, visits < 5)
 - Search expressions are translated to the underlying database format.
    -- SQLite databases use SQLite search capabilities.
    -- JSON databases provide equivalent search behavior where possible.
 - Free-text search matches entry title, description, link URL, and tags (EntryCompactedTags) by default.
 - Search can match the entry title.
 - Search can match the entry description.
 - Search can match the entry link URL.
 - Search can match entry tags.
 - Search can support expressions such as:
 - title LIKE '%something%'
 - description LIKE '%something%'
 - link LIKE '%something%'
 - tag LIKE '%something%'
 - Search implementation should use appropriate SQLite indexes where possible.
 - The search implementation should support large databases efficiently.
 - Ordering behavior:
    -- Queries support inline ordering directives: `order:<field>` or `sort:<field>` (e.g. `order:-votes`, `sort:published`).
    -- Direction: prefix witk `-` for descending (e.g. `-date_published`, `-followers_count`) and `+` or no prefix for ascending (e.g. `+votes`, `link`).
    -- Multiple ordering fields can be specified separated by commas: `e.g. -followers_count, -date_published, link`.
    -- Supported entry order fields: `date_published` (or `published`), `date_created` (or `created`), `page_rating_votes` (or `votes`), `page_rating` (or `rating`), `page_rating_visits` (or `visits`, `visit_count`), `link`.
    -- Supported social data order fields: `followers_count` (or `followers`, `socialdata_followers`, `socialdata__followers_count`), `view_count` (or `views`, `socialdata_views`), `stars`, `thumbs_up`, `thumbs_down`, `upvote_ratio`, `upvote_diff`, `date_updated`.
    -- Fallback order: when no explicit query order is specified, falls back to the active filter's order or `date_published DESC (nullslast), id DESC`.
 - search syntax might have effect on SearchViews (filter statement, or order by)

## EntryDetailScreen
Displays the details of an entry.

Provides the following actions:
 - Check later (adds or removes entry from Read Later).
 - Vote
 - Edit.
 - Set language
 - Url Preview.
 - Remove.
 - mark active (sets manual_status_code to 200)
 - mark dead (sets manual_status_code to 400)
 - update link data
 - reset link data
 - change publication date
 - copy link to clipboard

The screen displays, where available:
 - Thumbnail, or video playback frame (if thumbnail is available, if icons are enabled in configuration)
 - Title.
 - Link.
 - Date of publish
 - Tags, followed with pen icon to edit tags
 - Source information
 - Buttons for some operations like: "Check status", "Add vote"
   -- vote allows user to input digit between -100 and 100. The value can be defined from the user. It should not be 'increased or decreased. It is just defined by the user
 - Description. User should be able to select text in it. Should make https:// links a real links
 - Button to add a comment (with comments). Comments can be edited.
 - Other entry metadata.
 - Entry transition pane. The pane shows entries that the user previously visited from the current entry. Entry transitions are stored in UserEntryTransitionHistory.
 - back button returning to EntryListScreen should not refresh list, nor should scroll to the top, as it does not modify Entries, or results. It should if read later were changed and EntryList is with read later filter, or if EntryList is with sort by Visits
 - provide links leading to other places: web archive, schema validation, who is etc.
 - social data (number of views, followers), but only if social data for entry exists, and configuration.enable_social_data is true

## EntryEditScreen
 - Allows adding a new entry or editing an existing entry.
 - Provides input fields for entry metadata (URL, title, description, tags, author, etc.).
 - Does not allow to check link directly. There should be a lock icon, that needs to be pressed to change it

## SourcesListScreen
 - small search box at top with results list displayed by default (no big search box)
 - Provides buttons
    - add - prompts user to select source type (SOURCE_TYPE_RSS or SOURCE_TYPE_EMAIL)
    - fetch - visible when any sources is outdated or has consecutive errors and can be refreshed. Prompts user if sources with errors should be refetched
 - Selecting source opens SourceDetailScreen.
 - Provides search widget, similar to EntryListScreen
 - Similarly to EntryListScreen should contain "Search" button with a button to apply filter (order by title, or fetch time)
 - Filters should be by Url, Title, Fetch time, number of errors. By default by Url filter should be applied. A filter always need to be applied
 - Probably it would have to be a different search widget implementation from EntryListScreen. These can share same base class though
 - Source fetch means that body of page is fetched, should be RSS, entries are read from it, and inserted into linkdatamodel table.
 - If possible fetch/refresh button should spin if sources are being refreshed
 - Supports pull to refresh to reload sources from the active database
 - Displays a linear progress indicator showing sources update/refresh progress when SourceRefreshWorker is running
 - search widget should, just as EntryListScreen support LIKE syntax
 - should support selection of multiple entries, and perform actions on them (delete, refresh)

### SourceListItem - row in SourcesListScreen
 - Displays source thumbnail or favicon
 - Displays source title and URL
 - Displays a red dot badge on the item (top right) when the source requires refresh (outdated fetch)
 - Displays an error badge when consecutive errors occurred on fetch
 - Disabled sources apply configurable dead alpha

## SourceDetailScreen
 - Displays information about a source.
 - Provides following actions:
    -- Fetch / Update
    -- Edit.
    -- Remove.
    -- Discover Related URLs: probes source URL via webtoolkit BaseUrl to discover RSS/Atom feeds (BaseUrl.get_feeds()) and alternate URL variants (BaseUrl.get_urls()) such as canonical and channel links that differ from the source URL (unique).
 - The Fetch action downloads the source content from the internet.
     button should not be active, if it is fetch job (process-source) in jobs
 - The source content is expected to be RSS or a compatible feed.
 - Entries are extracted from the source content.
 - Extracted entries are inserted into the linkdatamodel table.
 - Existing entries should not be duplicated.

## SourceEditScreen
 - Allows adding a new RSS source or editing an existing source.
 - Provides input fields for source title, URL, and enabled status via shared SourceFormPane component.
 - Does not allow to check url directly. There should be a lock icon, that needs to be pressed to change it

## SourceEmailEditScreen
 - Allows adding a new Email source or editing an existing Email source.
 - Provides input fields for IMAP server URL, username, and password.
 - Automatically persists credentials into the credentials table and sets Source.credentials_id.
 - Saves changes to the sourcedatamodel table in the active database.
 - Only accessible when the active database is writable.
 - Email sources are supported by webtoolkit/webtoolkit/utils/emailreader. Is something is missing there indicate
 - Email sources entries are inserted into database as links, where link is in format email://{source.id}/{message.id}
 - emails are read only for 24 last hours

## DatabaseScreen
- displays database information
- Provides the following actions:
  -- Edit - edits display name of the database
  -- Alter Column - opens dialog to update column default value, nullability (NOT NULL), and backfill existing NULL records
  -- Fix Table Schema - synchronizes outdated SQLite tables with linkarchivetools.model.definitions.py (removes undefined columns, adds missing columns, reapplies default values)
- Displays the database name.
- Displays the database type.
- Displays the local file information.
- Displays the remote URL, if applicable.
- Displays the date of creation.
- Displays the date of last refresh/update.
- Displays the number of rows in relevant tables.
- Provides an action to clear the search history.
- Provides an action to clear the user's visited entries.
- Provides an action to clear the user's read later entries.
- Provides an action to clear the social data.
- Provides an action to clear the sources data.
- Provides an action to clear the links data (and cascades to dependent records).
- implement pull to refresh data about database
- user should be able to replace database with database from URL. It shall download and replace the database file. Should user restart process then?
- Dynamic Schema API:
  -- Provides JSON API endpoints for tables and columns inspection (`/api/database/tables`, `/api/database/tables/<table_name>/columns`).
  -- Provides JSON API endpoint to alter column default values and NOT NULL constraints (`/api/database/alter-column-default`).
  -- Provides JSON API endpoint to inspect schema diff against linkarchivetools definitions (`/api/database/tables/<table_name>/schema-diff`).
  -- Provides JSON API endpoint to fix table schema against definitions (`/api/database/tables/<table_name>/fix`).
  -- Provides JSON API endpoint to fix all outdated tables in batch (`/api/database/fix-all`).

## EntryRulesScreen
 - you can use fields: trigger_rule_url, rule_name, enabled, priority, block, trust, auto_tag, apply_age_limit, source_id. Other fields do not have to be used right now
 - trigger_rule_url supports re syntax ".*reddit.com.*" should work
 - multiple rules can be defined in a single rule, eg. ".*reddit.com.*, .*github.com.*"
 - Block entries are not displayed directly as a monolithic table in EntryRulesScreen to ensure fast rendering when handling thousands of entries. Instead, a "Blocked Urls" button with a badge count navigates to BlockEntriesScreen with search and pagination controls.
 - Test Link button: provides an interactive modal tool to test any candidate URL against rules and block entries. Shows whether the link is blocked, what actions are taken (block, trust, auto-tag, age limit), and lists all matching rules and block entries that affect it.

## BlockEntriesScreen
 - Displays BlockEntry items (blocked URLs, domains, and patterns) with server-side pagination and search.
 - Supports fast lookup, page controls (previous, next, page numbers), per-entry deletion, and adding new blocked URLs via modal or dedicated form.

## SearchView

 - support name, default, priority, filter_statement, and order_by.
    -- filter_statement: search filter expression using the standard search syntax.
    -- order_by: comma-separated list of ordering columns. Prefix with `-` for descending and `+` (or omitted) for ascending (e.g. `-followers_count, -date_published, link`, `-date_dead_since`). Supports all entry and social data ordering fields.
    -- `date_dead_since` ordering (aliases: `date_dead_since`, `dead_since`, `dead`): sorting by `-date_dead_since` or `date_dead_since` ensures entries that are dead (`date_dead_since IS NOT NULL`) are displayed first by utilizing `NULLS LAST`, keeping non-dead entries last.
 - currently it can be only used for searching linkdatamodel
