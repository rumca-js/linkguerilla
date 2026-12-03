# LinkGuerilla Class Diagrams

Modular class diagrams showing the core classes and their relationships across subsystems.

Rules:
 - not paths (just class names)

---

## 1. Repository Layer (`yafr/db/`)

All domain repositories inherit session lifecycle, CRUD helpers, and FIFO storage limits from [`BaseRepository`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/base_repository.py). [`BlockRepository`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/block_repository.py) composes [`BlockEntryListRepository`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/block_repository.py) and [`BlockEntryRepository`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/block_repository.py). [`AppLoggingHandler`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/logging_repository.py) routes Python log records (`>= NOTIFICATION`) into `applogging` via [`LoggingRepository`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/db/logging_repository.py).

```mermaid
classDiagram
    class BaseRepository~T~ {
        +session Session
        +get_by_id(model_cls, entity_id)
        +add(entity)
        +add_all(entities)
        +update(entity)
        +commit()
        +rollback()
    }

    class EntryRepository
    class SourceRepository
    class JobRepository
    class ConfigRepository
    class CredentialsRepository
    class HistoryRepository
    class RulesRepository
    class SearchViewRepository
    class GatewayRepository
    class SystemOperationRepository
    class LoggingRepository
    class BlockEntryListRepository
    class BlockEntryRepository
    class BlockRepository

    class AppLoggingHandler {
        +max_limit int
        +emit(record)
    }

    BaseRepository <|-- EntryRepository
    BaseRepository <|-- SourceRepository
    BaseRepository <|-- JobRepository
    BaseRepository <|-- ConfigRepository
    BaseRepository <|-- CredentialsRepository
    BaseRepository <|-- HistoryRepository
    BaseRepository <|-- RulesRepository
    BaseRepository <|-- SearchViewRepository
    BaseRepository <|-- GatewayRepository
    BaseRepository <|-- SystemOperationRepository
    BaseRepository <|-- LoggingRepository
    BaseRepository <|-- BlockEntryListRepository
    BaseRepository <|-- BlockEntryRepository
    BaseRepository <|-- BlockRepository

    BlockRepository *-- BlockEntryListRepository : list_repo
    BlockRepository *-- BlockEntryRepository : entry_repo
    AppLoggingHandler ..> LoggingRepository : persists logs
```

---

## 2. Entry & Source Ingestion, Rules & Preview Pipeline

[`BaseUrlBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/base_builder.py) encapsulates shared URL sanitization, `ConfigurationEntry` policy checks, `EntryRules` evaluation, and `BlockEntry` matching for both [`EntryBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/entry_builder.py) and [`SourceBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/source_builder.py). [`PreviewService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/preview_service.py) combines [`EntryBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/entry_builder.py), [`RuleService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/rule_service.py), and [`WebToolsWrapper`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/webtools_service.py) for dynamic URL inspection.

```mermaid
classDiagram
    class BaseUrlBuilder {
        +last_rejection_reason str
        +sanitize_url(raw_url) str
        +check_rules_and_blocks(cleaned_url, raw_url) tuple
    }

    class EntryBuilder {
        +is_duplicate(url) bool
        +can_build(url, source) tuple
        +build_entry(link, source) tuple
        +build_and_save(link, source) LinkDataModel
    }

    class SourceBuilder {
        +is_duplicate(url) bool
        +can_build(url, source_type) tuple
        +build_source(url, source_type) SourcesTable
        +build_and_save(url, source_type) SourcesTable
    }

    class RuleService {
        +match_url_patterns(pattern_str, url) str
        +test_url(url, session) dict
    }

    class PreviewService {
        +extract_youtube_video_id(url) str
        +inspect_url(url, session, timeout_s) dict
    }

    class WebToolsWrapper {
        +url str
        +is_remote bool
        +url_handler Union~BaseUrl, RemoteUrl~
        +get_response()
        +get_social_data() SocialData
        +get_social_properties() dict
        +is_status_active(session) bool
    }

    class ConfigRepository
    class RulesRepository
    class BlockEntryRepository
    class UrlLocation
    class BaseUrl
    class RemoteUrl

    BaseUrlBuilder <|-- EntryBuilder
    BaseUrlBuilder <|-- SourceBuilder
    BaseUrlBuilder ..> ConfigRepository : reads accept_* flags
    BaseUrlBuilder ..> RulesRepository : reads EntryRules
    BaseUrlBuilder ..> BlockEntryRepository : checks blocked URLs
    BaseUrlBuilder ..> RuleService : matches regex patterns
    BaseUrlBuilder ..> UrlLocation : cleans URLs

    PreviewService ..> EntryBuilder : cleans and checks URL
    PreviewService ..> RuleService : evaluates rules
    PreviewService ..> WebToolsWrapper : extracts metadata
    RuleService ..> RulesRepository : fetches active rules
    RuleService ..> BlockEntryRepository : checks block patterns
    WebToolsWrapper o-- BaseUrl : local crawl
    WebToolsWrapper o-- RemoteUrl : remote server
```

---

## 3. Source Fetching & Extraction Strategy

[`SourceService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/source_service.py) selects an extractor strategy by `source_type` (`RSS`, `EMAIL`, `PARSE`), evaluates payload hashes via [`FetchExtractionResult`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/source_service.py), and persists extracted entries through [`EntryBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/entry_builder.py).

```mermaid
classDiagram
    class SourceService {
        +get_refresh_status(session) dict
        +start_batch_refresh(source_ids, session) int
        +normalize_source_type(source_type) str
        +is_source_blocked(source, session) tuple
    }

    class FetchExtractionResult {
        +raw_entries list
        +page_hash bytes
        +body_hash bytes
        +is_unchanged bool
        +error str
        +consume bool
    }

    class RssSourceExtractor {
        +extract(source, op_data, session) FetchExtractionResult
    }

    class EmailSourceExtractor {
        +extract(source, op_data, session) FetchExtractionResult
    }

    class ParseSourceExtractor {
        +extract(source, op_data, session) FetchExtractionResult
    }

    class WebToolsWrapper
    class EmailReader
    class CredentialsRepository
    class SourceRepository
    class SourceBuilder
    class EntryBuilder

    SourceService ..> RssSourceExtractor : SOURCE_TYPE_RSS
    SourceService ..> EmailSourceExtractor : SOURCE_TYPE_EMAIL
    SourceService ..> ParseSourceExtractor : SOURCE_TYPE_PARSE
    SourceService ..> SourceRepository : updates/deletes sources
    SourceService ..> SourceBuilder : checks blocked source
    SourceService ..> EntryBuilder : saves extracted entries

    RssSourceExtractor ..> FetchExtractionResult : returns
    EmailSourceExtractor ..> FetchExtractionResult : returns
    ParseSourceExtractor ..> FetchExtractionResult : returns

    RssSourceExtractor ..> WebToolsWrapper : fetches RSS/Atom
    ParseSourceExtractor ..> WebToolsWrapper : parses HTML links
    EmailSourceExtractor ..> EmailReader : reads IMAP
    EmailSourceExtractor ..> CredentialsRepository : loads credentials
```

---

## 4. Background Job Execution & Workers (`yafr/workers/`)

[`JobExecutor`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/workers/job_executor.py) polls the queue, verifies WebTools connectivity, auto-enqueues outdated sources/entries when idle, and dispatches tasks through [`JobRegistry`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/workers/jobs/registry.py) to concrete [`BaseJobHandler`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/workers/jobs/base.py) implementations.

```mermaid
classDiagram
    class JobExecutor {
        +max_retries int
        +auto_refresh_sources bool
        +process_one(session) dict
        +enqueue_outdated_jobs(session)
        +run_loop(interval, max_jobs, stop_event) int
        +initialize_gateways(session) bool
    }

    class JobRegistry {
        +register(handler)
        +get_handler(job_type) BaseJobHandler
        +dispatch(job, session) dict
    }

    class BaseJobHandler {
        <<abstract>>
        +job_types tuple
        +can_handle(job_type) bool
        +execute(job, session)* dict
    }

    class ProcessSourceJobHandler
    class LinkUpdateDataJobHandler
    class LinkDownloadSocialJobHandler
    class CleanupJobHandler
    class GenericJobHandler

    class JobRepository
    class SystemOperationRepository
    class GatewayRepository
    class SourceService
    class WebToolsWrapper
    class EntryRepository
    class HistoryRepository
    class ConfigRepository

    JobExecutor --> JobRegistry : delegates dispatch
    JobExecutor ..> JobRepository : fetches/retries/archives jobs
    JobExecutor ..> SystemOperationRepository : records heartbeat
    JobExecutor ..> GatewayRepository : seeds gateways
    JobExecutor ..> WebToolsWrapper : checks online status

    JobRegistry o-- BaseJobHandler : registered handlers
    BaseJobHandler <|-- ProcessSourceJobHandler
    BaseJobHandler <|-- LinkUpdateDataJobHandler
    BaseJobHandler <|-- LinkDownloadSocialJobHandler
    BaseJobHandler <|-- CleanupJobHandler
    BaseJobHandler <|-- GenericJobHandler

    ProcessSourceJobHandler ..> SourceService : executes fetch
    LinkUpdateDataJobHandler ..> WebToolsWrapper : refreshes metadata
    LinkUpdateDataJobHandler ..> EntryRepository : updates LinkDataModel
    LinkDownloadSocialJobHandler ..> WebToolsWrapper : fetches SocialData
    LinkDownloadSocialJobHandler ..> EntryRepository : upserts SocialData
    CleanupJobHandler ..> EntryRepository : applies retention
    CleanupJobHandler ..> HistoryRepository : trims SearchHistory
    CleanupJobHandler ..> ConfigRepository : reads retention rules
```

---

## 5. Search Engine (`yafr/search/`)

[`SearchParser`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/parser.py) tokenizes user queries into a [`ParsedQuery`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/parser.py) AST of [`SearchClause`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/parser.py) predicates. [`SearchQueryBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/query_builder.py) and [`SourceSearchQueryBuilder`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/source_query_builder.py) compile the AST into SQLAlchemy `Select` statements, while [`FilterRegistry`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/search/filters.py) merges system filters with saved `SearchView` presets.

```mermaid
classDiagram
    class SearchParser {
        +OPERATORS tuple
        +parse(raw_query) ParsedQuery
    }

    class ParsedQuery {
        +raw_query str
        +clauses list~SearchClause~
        +order_by str
        +is_empty bool
    }

    class SearchClause {
        +field str
        +operator str
        +value str
        +negated bool
    }

    class FilterRegistry {
        +get_system_filters() list~SearchFilter~
        +get_available_filters(session) list~SearchFilter~
    }

    class SearchFilter {
        +id str
        +name str
        +is_default bool
        +hover_text str
    }

    class SearchQueryBuilder {
        +build_select(parsed_query, filter_id, limit, offset) Select
    }

    class SourceSearchQueryBuilder {
        +build_select(parsed_query, filter_id, limit, offset) Select
        +execute_search(session, parsed_query) tuple
    }

    SearchParser ..> ParsedQuery : creates
    ParsedQuery *-- SearchClause : clauses
    FilterRegistry ..> SearchFilter : returns
    SearchQueryBuilder ..> ParsedQuery : compiles entry query
    SourceSearchQueryBuilder ..> ParsedQuery : compiles source query
```

---

## 6. Database Administration & Configuration Services

[`DatabaseService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/database_service.py) handles DB stats, remote `.db` replacement, and delegates dynamic table inspection and SQLite schema reconciliation to [`SchemaService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/schema_service.py). [`ConfigService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/config_service.py), [`CredentialsService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/credentials_service.py), and [`SearchViewService`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/services/search_view_service.py) coordinate domain CRUD over their respective repositories, backed by startup settings in [`Config`](file:///home/hunter/WorkDir/git/linkguerilla/yafr/config.py).

```mermaid
classDiagram
    class Config {
        +VERSION str
        +INSTANCE_TITLE str
        +HOST str
        +PORT int
        +DATABASE_PATH str
    }

    class DatabaseService {
        +get_active_db_path() str
        +get_database_info(session) dict
    }

    class SchemaService {
        +get_tables(engine) list
        +get_table_columns(table_name, engine) list
        +alter_column_default(table_name, column_name)
        +get_schema_diff(table_name, engine) dict
        +fix_table_schema(table_name, engine) dict
        +fix_all_tables(reapply_defaults, engine) dict
    }

    class ConfigService
    class CredentialsService
    class SearchViewService
    class JobService

    class ConfigRepository
    class EntryRepository
    class SourceRepository
    class HistoryRepository
    class CredentialsRepository
    class SearchViewRepository
    class JobRepository

    DatabaseService ..> Config : reads DATABASE_PATH
    DatabaseService ..> SchemaService : delegates schema ops
    DatabaseService ..> ConfigRepository : updates DB config
    DatabaseService ..> EntryRepository : clears entries
    DatabaseService ..> SourceRepository : clears sources
    DatabaseService ..> HistoryRepository : clears history

    ConfigService ..> ConfigRepository : manages ConfigurationEntry
    CredentialsService ..> CredentialsRepository : manages Credentials
    SearchViewService ..> SearchViewRepository : manages SearchView
    JobService ..> JobRepository : manages BackgroundJob
```
