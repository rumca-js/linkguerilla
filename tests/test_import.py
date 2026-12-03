"""
Unit and integration tests for Data Import:
- ImportService (path sandboxing, listing, validation, JSON links/sources import)
- ImportJobHandler (JOB_IMPORT_FROM_FILES execution)
- /api/import/* endpoints
- /import ImportView route
"""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linkarchivetools.model.definitions import BackgroundJob, LinkDataModel, SourcesTable

from yafr.app import create_app
from yafr.db import close_session, get_session
from yafr.services.import_service import ImportService
from yafr.services.job_service import JOB_IMPORT_FROM_FILES
from yafr.workers.jobs.import_jobs import ImportJobHandler


class TestImportFeature(unittest.TestCase):
    """Test suite for ImportService, ImportJobHandler, /api/import/*, and /import."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.import_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_IMPORT_DIR": str(self.import_root)}
        )
        self.env_patcher.start()

        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()

    def tearDown(self):
        close_session()
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def _write_json(self, rel_path: str, payload) -> Path:
        target = self.import_root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload), encoding="utf-8")
        return target

    def test_resolve_import_path_blocks_traversal(self):
        with self.assertRaises(ValueError):
            ImportService.resolve_import_path("../outside.json")
        with self.assertRaises(ValueError):
            ImportService.resolve_import_path("/etc/passwd")

    def test_list_import_entries_and_validate_path(self):
        self._write_json(
            "links.json",
            [{"link": "https://example.com/article-1", "title": "Article 1"}],
        )
        self._write_json(
            "feeds/sources.json",
            [
                {
                    "url": "https://example.com/feed.xml",
                    "title": "Example Feed",
                    "source_type": "RSS",
                }
            ],
        )
        (self.import_root / ".hidden.json").write_text("[]", encoding="utf-8")

        entries = ImportService.list_import_entries()
        names = [e["name"] for e in entries]
        self.assertIn("feeds", names)
        self.assertIn("links.json", names)
        self.assertNotIn(".hidden.json", names)

        val_links = ImportService.validate_path("links.json")
        self.assertTrue(val_links["ok"])
        self.assertFalse(val_links["is_dir"])
        self.assertEqual(val_links["file_count"], 1)
        self.assertEqual(val_links["detected_type"], "links")

        val_sources = ImportService.validate_path("feeds")
        self.assertTrue(val_sources["ok"])
        self.assertTrue(val_sources["is_dir"])
        self.assertEqual(val_sources["file_count"], 1)
        self.assertEqual(val_sources["detected_type"], "sources")

    def test_import_path_links_and_duplicate_skip(self):
        self._write_json(
            "links.json",
            [
                {
                    "link": "https://example.com/post-1",
                    "title": "Post 1",
                    "tags": ["python", "news"],
                },
                {
                    "link": "https://example.com/post-2",
                    "title": "Post 2",
                },
            ],
        )

        res1 = ImportService.import_path(
            path="links.json", target="auto", session=self.session
        )
        self.assertEqual(res1["imported"], 2)
        self.assertEqual(res1["skipped"], 0)
        self.assertEqual(res1["failed"], 0)
        self.assertEqual(res1["files_processed"], 1)
        self.assertEqual(self.session.query(LinkDataModel).count(), 2)

        # Re-importing same file skips existing duplicates
        res2 = ImportService.import_path(
            path="links.json", target="links", session=self.session
        )
        self.assertEqual(res2["imported"], 0)
        self.assertEqual(res2["skipped"], 2)
        self.assertEqual(self.session.query(LinkDataModel).count(), 2)

    def test_import_path_sources_and_duplicate_skip(self):
        self._write_json(
            "sources.json",
            {
                "sources": [
                    {
                        "url": "https://example.com/rss.xml",
                        "title": "Example RSS",
                        "source_type": "RSS",
                    }
                ]
            },
        )

        res1 = ImportService.import_path(
            path="sources.json", target="auto", session=self.session
        )
        self.assertEqual(res1["imported"], 1)
        self.assertEqual(res1["skipped"], 0)
        self.assertEqual(self.session.query(SourcesTable).count(), 1)

        res2 = ImportService.import_path(
            path="sources.json", target="sources", session=self.session
        )
        self.assertEqual(res2["imported"], 0)
        self.assertEqual(res2["skipped"], 1)

    def test_import_job_handler_executes_successfully(self):
        self._write_json(
            "batch.json",
            [{"link": "https://example.com/job-link", "title": "Job Link"}],
        )
        job = BackgroundJob(
            job=JOB_IMPORT_FROM_FILES,
            subject="batch.json",
            args=json.dumps({"target": "links", "conflict_strategy": "skip"}),
            priority=50,
            enabled=True,
        )
        self.session.add(job)
        self.session.commit()

        handler = ImportJobHandler()
        result = handler.execute(job, self.session)
        self.assertTrue(result["success"])
        self.assertEqual(result["imported"], 1)
        self.assertEqual(self.session.query(LinkDataModel).count(), 1)

    def test_api_import_endpoints(self):
        self._write_json(
            "sample.json",
            [{"link": "https://example.com/api-import", "title": "API Import"}],
        )

        # GET /api/import/files
        resp_files = self.client.get("/api/import/files")
        self.assertEqual(resp_files.status_code, 200)
        data_files = resp_files.get_json()
        self.assertTrue(data_files["ok"])
        self.assertEqual(len(data_files["entries"]), 1)
        self.assertEqual(data_files["entries"][0]["name"], "sample.json")

        # POST /api/import/validate-path (valid)
        resp_val = self.client.post(
            "/api/import/validate-path", json={"path": "sample.json"}
        )
        self.assertEqual(resp_val.status_code, 200)
        data_val = resp_val.get_json()
        self.assertTrue(data_val["ok"])
        self.assertEqual(data_val["detected_type"], "links")

        # POST /api/import/validate-path (traversal blocked)
        resp_bad = self.client.post(
            "/api/import/validate-path", json={"path": "../secret.json"}
        )
        self.assertEqual(resp_bad.status_code, 400)
        self.assertFalse(resp_bad.get_json()["ok"])

        # POST /api/import/enqueue (invalid target)
        resp_bad_target = self.client.post(
            "/api/import/enqueue",
            json={"path": "sample.json", "target": "invalid"},
        )
        self.assertEqual(resp_bad_target.status_code, 400)

        # POST /api/import/enqueue (valid)
        resp_enq = self.client.post(
            "/api/import/enqueue",
            json={
                "path": "sample.json",
                "target": "links",
                "conflict_strategy": "skip",
            },
        )
        self.assertEqual(resp_enq.status_code, 200)
        data_enq = resp_enq.get_json()
        self.assertTrue(data_enq["ok"])
        self.assertEqual(data_enq["job_type"], JOB_IMPORT_FROM_FILES)

        jobs = self.session.query(BackgroundJob).all()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].job, JOB_IMPORT_FROM_FILES)
        self.assertEqual(jobs[0].subject, "sample.json")

    def test_import_view_route(self):
        self._write_json(
            "view_test.json",
            [{"link": "https://example.com/view-test", "title": "View Test"}],
        )
        resp = self.client.get("/import")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Data Import", html)
        self.assertIn(str(self.import_root), html)
        self.assertIn("view_test.json", html)
        self.assertIn("import.js", html)
        self.assertIn("navbarSystemDropdown", html)
        self.assertIn("System", html)
