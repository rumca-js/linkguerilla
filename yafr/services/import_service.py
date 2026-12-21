"""
Data Import Service and Modular Importers for YAFR.

Imports links and sources exclusively from the configured import directory
(Config.get_import_dir(), defaulting to import/), enforcing EntryBuilder and
SourceBuilder validation pipelines (ConfigurationEntry policies, EntryRules,
BlockEntry, and duplicate skipping).
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import uuid

from linkarchivetools.model.definitions import ReadLater
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from sqlalchemy.orm import Session

from yafr.config import Config
from yafr.db.session import get_session
from yafr.services.entry_builder import EntryBuilder
from yafr.services.job_service import JobService
from yafr.services.source_builder import SourceBuilder

JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA

logger = logging.getLogger(__name__)

SUPPORTED_IMPORT_TARGETS = ("auto", "links", "sources")
SUPPORTED_CONFLICT_STRATEGIES = ("skip",)
BATCH_COMMIT_SIZE = 100


class BaseImporter(ABC):
    """
    Abstract importer strategy for persisting parsed records into the database.
    """

    target_name: str = "unknown"

    @abstractmethod
    def can_import(self, records: List[Dict[str, Any]]) -> bool:
        """
        Determines whether this importer matches the structure of parsed records.
        """
        raise NotImplementedError

    @abstractmethod
    def import_records(
        self,
        records: List[Dict[str, Any]],
        session: Session,
        conflict_strategy: str = "skip",
    ) -> Dict[str, Any]:
        """
        Persists a list of parsed record dicts and returns import statistics.
        """
        raise NotImplementedError


class JsonLinkImporter(BaseImporter):
    """
    Importer strategy for JSON link records -> LinkDataModel via EntryBuilder.
    """

    target_name = "links"

    def can_import(self, records: List[Dict[str, Any]]) -> bool:
        for rec in records:
            if isinstance(rec, dict) and (rec.get("link") or rec.get("url")):
                return True
        return False

    def import_records(
        self,
        records: List[Dict[str, Any]],
        session: Session,
        conflict_strategy: str = "skip",
    ) -> Dict[str, Any]:
        builder = EntryBuilder(session=session)
        imported = 0
        skipped = 0
        failed = 0
        errors: List[str] = []
        pending_batch = 0

        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                failed += 1
                errors.append(f"Record #{idx + 1}: expected JSON object.")
                continue

            raw_link = (rec.get("link") or rec.get("url") or "").strip()
            if not raw_link:
                failed += 1
                errors.append(f"Record #{idx + 1}: missing 'link' or 'url'.")
                continue

            if conflict_strategy == "skip" and builder.is_duplicate(raw_link):
                skipped += 1
                continue

            raw_tags = rec.get("tags")
            tags: Optional[List[str]] = None
            if isinstance(raw_tags, list):
                tags = [str(t).strip() for t in raw_tags if str(t).strip()]
            elif isinstance(raw_tags, str) and raw_tags.strip():
                tags = [t.strip() for t in raw_tags.split(",") if t.strip()]

            status_code = rec.get("status_code")
            try:
                resolved_status = int(status_code) if status_code is not None else 200
            except (TypeError, ValueError):
                resolved_status = 200

            age_val = rec.get("age")
            try:
                resolved_age = int(age_val) if age_val is not None else None
            except (TypeError, ValueError):
                resolved_age = None

            entry = builder.build_and_save(
                link=raw_link,
                title=rec.get("title"),
                description=rec.get("description"),
                thumbnail=rec.get("thumbnail"),
                author=rec.get("author"),
                album=rec.get("album"),
                language=rec.get("language"),
                age=resolved_age,
                date_published=rec.get("date_published"),
                status_code=resolved_status,
                tags=tags,
                commit=False,
                check_duplicates=(conflict_strategy == "skip"),
                ignore_policy=bool(rec.get("ignore_policy", False)),
                bookmarked=bool(rec.get("bookmarked", False)),
                permanent=bool(rec.get("permanent", False)),
                source_url=rec.get("source_url"),
            )

            if entry is not None:
                if rec.get("read_later"):
                    session.add(ReadLater(entry_id=entry.id, user_id=1))
                imported += 1
                pending_batch += 1
                if pending_batch >= BATCH_COMMIT_SIZE:
                    session.commit()
                    pending_batch = 0
            else:
                reason = builder.last_rejection_reason or "Rejected by EntryBuilder"
                if reason.startswith("Duplicate entry:"):
                    skipped += 1
                else:
                    failed += 1
                    errors.append(f"{raw_link}: {reason}")

        if pending_batch > 0:
            session.commit()

        return {
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
            "errors": errors,
        }


class JsonSourceImporter(BaseImporter):
    """
    Importer strategy for JSON source records -> SourcesTable via SourceBuilder.
    Enforces EntryRules, BlockEntry, ConfigurationEntry policies, and duplicate skip.
    """

    target_name = "sources"

    SOURCE_HINT_KEYS = {
        "feed_url",
        "source_type",
        "fetch_period",
        "xpath",
        "auto_tag",
        "auto_add_to_read_later",
        "category_name",
        "subcategory_name",
    }

    def can_import(self, records: List[Dict[str, Any]]) -> bool:
        for rec in records:
            if not isinstance(rec, dict):
                continue
            if any(k in rec for k in self.SOURCE_HINT_KEYS):
                return True
            raw_type = str(rec.get("type") or "").strip().upper()
            if raw_type in ("RSS", "PARSE", "EMAIL"):
                return True
        return False

    def import_records(
        self,
        records: List[Dict[str, Any]],
        session: Session,
        conflict_strategy: str = "skip",
    ) -> Dict[str, Any]:
        builder = SourceBuilder(session=session)
        imported = 0
        skipped = 0
        failed = 0
        errors: List[str] = []
        pending_batch = 0

        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                failed += 1
                errors.append(f"Record #{idx + 1}: expected JSON object.")
                continue

            raw_url = (rec.get("url") or rec.get("feed_url") or "").strip()
            if not raw_url:
                failed += 1
                errors.append(f"Record #{idx + 1}: missing 'url' or 'feed_url'.")
                continue

            if conflict_strategy == "skip" and builder.is_duplicate(raw_url):
                skipped += 1
                continue

            raw_type = rec.get("source_type") or rec.get("type")
            source_type = (
                str(raw_type).strip().upper()
                if raw_type is not None and str(raw_type).strip()
                else None
            )

            fetch_period = rec.get("fetch_period")
            try:
                resolved_period = (
                    int(fetch_period) if fetch_period is not None else None
                )
            except (TypeError, ValueError):
                resolved_period = None

            age_val = rec.get("age")
            try:
                resolved_age = int(age_val) if age_val is not None else None
            except (TypeError, ValueError):
                resolved_age = None

            auto_tag_raw = rec.get("auto_tag")
            if isinstance(auto_tag_raw, list):
                auto_tag = ", ".join(str(t).strip() for t in auto_tag_raw if str(t).strip())
            else:
                auto_tag = auto_tag_raw

            source = builder.build_and_save(
                url=raw_url,
                title=rec.get("title"),
                source_type=source_type,
                enabled=bool(rec.get("enabled", True)),
                auto_add_to_read_later=bool(rec.get("auto_add_to_read_later", False)),
                auto_tag=auto_tag,
                favicon=rec.get("favicon"),
                xpath=rec.get("xpath"),
                fetch_period=resolved_period,
                category_name=rec.get("category_name"),
                subcategory_name=rec.get("subcategory_name"),
                language=rec.get("language"),
                age=resolved_age,
                commit=False,
                check_duplicates=(conflict_strategy == "skip"),
            )

            if source is not None:
                imported += 1
                pending_batch += 1
                if pending_batch >= BATCH_COMMIT_SIZE:
                    session.commit()
                    pending_batch = 0
            else:
                reason = builder.last_rejection_reason or "Rejected by SourceBuilder"
                if reason.startswith("Duplicate source:"):
                    skipped += 1
                else:
                    failed += 1
                    errors.append(f"{raw_url}: {reason}")

        if pending_batch > 0:
            session.commit()

        return {
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
            "errors": errors,
        }


class ImportService:
    """
    Coordinates path resolution within the dedicated import directory,
    JSON discovery/parsing, target auto-detection, and importer dispatch.
    """

    _link_importer = JsonLinkImporter()
    _source_importer = JsonSourceImporter()

    @classmethod
    def get_import_root(
        cls,
        import_root: Optional[Union[str, Path]] = None,
        create: bool = True,
    ) -> Path:
        """
        Returns the resolved path to the dedicated import directory.
        """
        root = (
            Path(import_root).expanduser().resolve()
            if import_root is not None
            else Config.get_import_dir()
        )
        if create:
            root.mkdir(parents=True, exist_ok=True)
        return root

    @classmethod
    def resolve_import_path(
        cls,
        raw_path: Optional[str] = None,
        import_root: Optional[Union[str, Path]] = None,
    ) -> Path:
        """
        Resolves a relative or absolute path strictly within the dedicated import directory.
        Empty or '.' resolves to the import root itself.

        Raises ValueError if the resolved path escapes the import directory.
        """
        root = cls.get_import_root(import_root=import_root, create=True)
        cleaned = (raw_path or "").strip()
        if not cleaned or cleaned == ".":
            return root

        candidate = Path(cleaned).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        resolved = candidate.resolve()

        if not resolved.is_relative_to(root):
            raise ValueError(
                f"Import path '{cleaned}' must stay inside the import directory ({root})."
            )
        return resolved

    @classmethod
    def _relative_display_path(cls, target: Path, root: Path) -> str:
        if target == root:
            return "."
        return str(target.relative_to(root))

    @classmethod
    def list_import_entries(
        cls, import_root: Optional[Union[str, Path]] = None
    ) -> List[Dict[str, Any]]:
        """
        Lists JSON files and subdirectories present inside the dedicated import directory.
        """
        root = cls.get_import_root(import_root=import_root, create=True)
        entries: List[Dict[str, Any]] = []

        for child in sorted(root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if child.name.startswith("."):
                continue
            rel = str(child.relative_to(root))
            if child.is_dir():
                json_count = sum(1 for _ in child.rglob("*.json"))
                entries.append(
                    {
                        "path": rel,
                        "name": child.name,
                        "is_dir": True,
                        "file_count": json_count,
                        "size_bytes": 0,
                    }
                )
            elif child.suffix.lower() == ".json":
                entries.append(
                    {
                        "path": rel,
                        "name": child.name,
                        "is_dir": False,
                        "file_count": 1,
                        "size_bytes": child.stat().st_size,
                    }
                )

        return entries

    @classmethod
    def _discover_json_files(cls, target_path: Path) -> List[Path]:
        if target_path.is_file():
            if target_path.suffix.lower() != ".json":
                raise ValueError(
                    f"Unsupported file type '{target_path.suffix}'. Only .json files are supported."
                )
            return [target_path]
        if target_path.is_dir():
            return sorted(
                p for p in target_path.rglob("*.json") if p.is_file() and not p.name.startswith(".")
            )
        return []

    @classmethod
    def _extract_records(
        cls, data: Any, explicit_target: str = "auto"
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """
        Normalizes parsed JSON payload into a list of dicts and optional wrapper target hint.
        """
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)], None

        if isinstance(data, dict):
            if "sources" in data and isinstance(data["sources"], list):
                return (
                    [item for item in data["sources"] if isinstance(item, dict)],
                    "sources",
                )
            for key in ("links", "entries"):
                if key in data and isinstance(data[key], list):
                    return (
                        [item for item in data[key] if isinstance(item, dict)],
                        "links",
                    )
            for key in ("items", "data"):
                if key in data and isinstance(data[key], list):
                    return (
                        [item for item in data[key] if isinstance(item, dict)],
                        None,
                    )
            return [data], None

        return [], None

    @classmethod
    def detect_target(cls, records: List[Dict[str, Any]]) -> str:
        """
        Infers whether parsed JSON records represent 'sources' or 'links'.
        """
        if not records:
            return "unknown"
        if cls._source_importer.can_import(records):
            return "sources"
        if cls._link_importer.can_import(records):
            return "links"
        return "unknown"

    @classmethod
    def validate_path(
        cls,
        raw_path: Optional[str] = None,
        import_root: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Validates a candidate path inside the dedicated import directory and summarizes
        discoverable JSON files and detected record type.
        """
        root = cls.get_import_root(import_root=import_root, create=True)
        resolved = cls.resolve_import_path(raw_path, import_root=root)

        if not resolved.exists():
            raise FileNotFoundError(
                f"Path '{cls._relative_display_path(resolved, root)}' does not exist in import directory."
            )

        files = cls._discover_json_files(resolved)
        detected_types = set()
        for fpath in files[:10]:
            try:
                payload = json.loads(fpath.read_text(encoding="utf-8"))
                records, wrapper_hint = cls._extract_records(payload)
                inferred = wrapper_hint or cls.detect_target(records)
                if inferred and inferred != "unknown":
                    detected_types.add(inferred)
            except Exception:
                continue

        if len(detected_types) == 1:
            detected_type = next(iter(detected_types))
        elif len(detected_types) > 1:
            detected_type = "mixed"
        else:
            detected_type = "unknown"

        return {
            "ok": True,
            "path": cls._relative_display_path(resolved, root),
            "resolved_path": str(resolved),
            "import_root": str(root),
            "is_dir": resolved.is_dir(),
            "file_count": len(files),
            "detected_type": detected_type,
        }

    @classmethod
    def import_path(
        cls,
        path: Optional[str] = None,
        target: str = "auto",
        conflict_strategy: str = "skip",
        session: Optional[Session] = None,
        import_root: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Imports JSON files from a file or directory inside the dedicated import root.

        :param path: File or directory path relative to import_root (or empty/'.' for entire import_root)
        :param target: 'auto', 'links', or 'sources'
        :param conflict_strategy: Duplicate handling policy ('skip')
        :param session: Optional active SQLAlchemy session
        :param import_root: Optional override for the import root directory
        :return: Summary dictionary with imported, skipped, failed, files_processed, errors
        """
        norm_target = (target or "auto").strip().lower()
        if norm_target not in SUPPORTED_IMPORT_TARGETS:
            raise ValueError(
                f"Unsupported import target '{target}'. Must be one of {SUPPORTED_IMPORT_TARGETS}."
            )

        norm_strategy = (conflict_strategy or "skip").strip().lower()
        if norm_strategy not in SUPPORTED_CONFLICT_STRATEGIES:
            raise ValueError(
                f"Unsupported conflict strategy '{conflict_strategy}'."
            )

        root = cls.get_import_root(import_root=import_root, create=True)
        resolved = cls.resolve_import_path(path, import_root=root)

        if not resolved.exists():
            raise FileNotFoundError(
                f"Import path '{cls._relative_display_path(resolved, root)}' does not exist in import directory."
            )

        files = cls._discover_json_files(resolved)
        if not files:
            return {
                "imported": 0,
                "skipped": 0,
                "failed": 0,
                "files_processed": 0,
                "errors": [
                    f"No .json files found at '{cls._relative_display_path(resolved, root)}'."
                ],
            }

        sess = session or get_session()
        total_imported = 0
        total_skipped = 0
        total_failed = 0
        files_processed = 0
        all_errors: List[str] = []

        for fpath in files:
            rel_name = cls._relative_display_path(fpath, root)
            try:
                raw_text = fpath.read_text(encoding="utf-8")
                payload = json.loads(raw_text)
            except Exception as err:
                logger.warning("Failed to parse JSON file %s: %s", rel_name, err)
                total_failed += 1
                all_errors.append(f"{rel_name}: Invalid JSON ({err})")
                continue

            records, wrapper_hint = cls._extract_records(
                payload, explicit_target=norm_target
            )
            if not records:
                files_processed += 1
                continue

            effective_target = norm_target
            if effective_target == "auto":
                effective_target = wrapper_hint or cls.detect_target(records)

            if effective_target == "sources":
                importer: BaseImporter = cls._source_importer
            else:
                importer = cls._link_importer

            res = importer.import_records(
                records, session=sess, conflict_strategy=norm_strategy
            )
            total_imported += res["imported"]
            total_skipped += res["skipped"]
            total_failed += res["failed"]
            for err in res["errors"]:
                all_errors.append(f"{rel_name}: {err}")
            files_processed += 1

        return {
            "imported": total_imported,
            "skipped": total_skipped,
            "failed": total_failed,
            "files_processed": files_processed,
            "errors": all_errors,
        }

    @classmethod
    def enqueue_batch_import(
        cls,
        records: List[Dict[str, Any]],
        target: str,
        conflict_strategy: str = "skip",
        session: Optional[Session] = None,
        import_root: Optional[Union[str, Path]] = None,
        prefix: str = "batch",
    ) -> Dict[str, Any]:
        """
        Writes a collision-free JSON file inside the dedicated import directory
        and enqueues JOB_IMPORT_DATA with delete_after_import=True.
        """
        norm_target = (target or "auto").strip().lower()
        if norm_target not in SUPPORTED_IMPORT_TARGETS:
            raise ValueError(
                f"Unsupported import target '{target}'. Must be one of {SUPPORTED_IMPORT_TARGETS}."
            )

        root = cls.get_import_root(import_root=import_root, create=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        unique_id = uuid.uuid4().hex[:8]
        safe_prefix = "".join(
            ch for ch in (prefix or "batch") if ch.isalnum() or ch in ("-", "_")
        ) or "batch"
        filename = f"{safe_prefix}_{stamp}_{unique_id}.json"
        file_path = root / filename
        file_path.write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        sess = session or get_session()
        args_json = json.dumps(
            {
                "target": norm_target,
                "conflict_strategy": conflict_strategy,
                "delete_after_import": True,
            }
        )
        job = JobService.create_job(
            job=JOB_IMPORT_DATA,
            subject=filename,
            args=args_json,
            priority=50,
            session=sess,
        )
        return {
            "job_id": job.id,
            "job_type": JOB_IMPORT_DATA,
            "file": filename,
            "count": len(records),
        }

    @classmethod
    def delete_import_file(
        cls,
        raw_path: str,
        import_root: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Deletes a single file strictly inside the dedicated import directory.
        Refuses to delete the import root, directories, or paths outside import_root.
        """
        root = cls.get_import_root(import_root=import_root, create=True)
        resolved = cls.resolve_import_path(raw_path, import_root=root)

        if resolved == root:
            raise ValueError("Cannot delete the import root directory.")
        if not resolved.exists():
            raise FileNotFoundError(
                f"File '{cls._relative_display_path(resolved, root)}' does not exist."
            )
        if not resolved.is_file():
            raise ValueError(
                f"'{cls._relative_display_path(resolved, root)}' is a directory; only files can be deleted."
            )

        rel_path = cls._relative_display_path(resolved, root)
        resolved.unlink()
        return {
            "ok": True,
            "path": rel_path,
            "message": f"Deleted '{rel_path}'.",
        }
