"""
Unit and integration tests for Data Import:
- ImportService (path sandboxing, listing, validation, JSON links/sources import)
- ImportJobHandler (JOB_IMPORT_DATA execution)
- /api/import/* endpoints
- /import ImportView route
"""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linkarchivetools.model.definitions import BackgroundJob, LinkDataModel, ReadLater, SourcesTable
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataimport import ImportService

from yafr.app import create_app
from yafr.db import close_session, get_session
from yafr.workers.jobs.import_jobs import ImportJobHandler

JOB_IMPORT_DATA = BackgroundJobService.JOB_IMPORT_DATA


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
        svc = ImportService(session=self.session)
        with self.assertRaises(ValueError):
            svc.resolve_import_path("../outside.json", import_root=self.import_root)
        with self.assertRaises(ValueError):
            svc.resolve_import_path("/etc/passwd", import_root=self.import_root)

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

        svc = ImportService(session=self.session)
        entries = svc.list_import_entries(import_root=self.import_root)
        names = [e["name"] for e in entries]
        self.assertIn("feeds", names)
        self.assertIn("links.json", names)
        self.assertNotIn(".hidden.json", names)

        val_links = svc.validate_path("links.json", import_root=self.import_root)
        self.assertTrue(val_links["ok"])
        self.assertFalse(val_links["is_dir"])
        self.assertEqual(val_links["file_count"], 1)
        self.assertEqual(val_links["detected_type"], "links")

        val_sources = svc.validate_path("feeds", import_root=self.import_root)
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

        svc = ImportService(session=self.session)
        res1 = svc.import_path(
            path="links.json",
            target="auto",
            import_root=self.import_root,
            commit=True,
        )
        self.assertEqual(res1["imported"], 2)
        self.assertEqual(res1["skipped"], 0)
        self.assertEqual(res1["failed"], 0)
        self.assertEqual(res1["files_processed"], 1)
        self.assertEqual(self.session.query(LinkDataModel).count(), 2)

        # Re-importing same file skips existing duplicates
        res2 = svc.import_path(
            path="links.json",
            target="links",
            import_root=self.import_root,
            commit=True,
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

        svc = ImportService(session=self.session)
        res1 = svc.import_path(
            path="sources.json",
            target="auto",
            import_root=self.import_root,
            commit=True,
        )
        self.assertEqual(res1["imported"], 1)
        self.assertEqual(res1["skipped"], 0)
        self.assertEqual(self.session.query(SourcesTable).count(), 1)

        res2 = svc.import_path(
            path="sources.json",
            target="sources",
            import_root=self.import_root,
            commit=True,
        )
        self.assertEqual(res2["imported"], 0)
        self.assertEqual(res2["skipped"], 1)

    def test_import_job_handler_executes_successfully(self):
        self._write_json(
            "batch.json",
            [{"link": "https://example.com/job-link", "title": "Job Link"}],
        )
        job = BackgroundJob(
            job=JOB_IMPORT_DATA,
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
        self.assertEqual(data_enq["job_type"], JOB_IMPORT_DATA)

        jobs = self.session.query(BackgroundJob).all()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].job, JOB_IMPORT_DATA)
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

    def test_enqueue_batch_import_unique_filenames(self):
        svc = ImportService(session=self.session)
        r1 = svc.enqueue_batch_import(
            records=[{"link": "https://example.com/u1"}],
            target="links",
            import_root=self.import_root,
            prefix="batch_links",
        )
        r2 = svc.enqueue_batch_import(
            records=[{"link": "https://example.com/u2"}],
            target="links",
            import_root=self.import_root,
            prefix="batch_links",
        )
        self.session.commit()
        self.assertNotEqual(r1["file"], r2["file"])
        self.assertTrue((self.import_root / r1["file"]).is_file())
        self.assertTrue((self.import_root / r2["file"]).is_file())

    def test_entries_batch_add_above_limit_queues_and_deletes_file(self):
        links = [f"https://example.com/bulk-link-{i}" for i in range(205)]
        resp = self.client.post(
            "/api/entries/batch-add",
            json={"links": links, "tags": ["bulk"], "read_later": True},
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertTrue(payload["success"])
        data = payload["data"]
        self.assertTrue(data["queued"])
        self.assertEqual(data["total_submitted"], 205)

        batch_file = self.import_root / data["file"]
        self.assertTrue(batch_file.is_file())

        job = self.session.get(BackgroundJob, data["job_id"])
        self.assertIsNotNone(job)
        self.assertEqual(job.job, JOB_IMPORT_DATA)

        result = ImportJobHandler().execute(job, self.session)
        self.assertTrue(result["success"])
        self.assertEqual(result["imported"], 205)
        self.assertEqual(self.session.query(LinkDataModel).count(), 205)
        self.assertEqual(self.session.query(ReadLater).count(), 205)
        self.assertFalse(batch_file.exists())

    def test_sources_batch_add_above_limit_queues_and_deletes_file(self):
        sources = [
            {"url": f"https://example.com/feed-{i}.xml", "source_type": "RSS"}
            for i in range(105)
        ]
        resp = self.client.post(
            "/api/sources/batch-add",
            json={"sources": sources},
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertTrue(payload["success"])
        self.assertTrue(payload["queued"])
        self.assertEqual(payload["total_submitted"], 105)

        batch_file = self.import_root / payload["file"]
        self.assertTrue(batch_file.is_file())

        job = self.session.get(BackgroundJob, payload["job_id"])
        self.assertIsNotNone(job)
        self.assertEqual(job.job, JOB_IMPORT_DATA)

        result = ImportJobHandler().execute(job, self.session)
        self.assertTrue(result["success"])
        self.assertEqual(result["imported"], 105)
        self.assertEqual(self.session.query(SourcesTable).count(), 105)
        self.assertFalse(batch_file.exists())

    def test_api_import_delete_file(self):
        fpath = self._write_json("to_delete.json", [{"link": "https://example.com/del"}])
        (self.import_root / "subdir").mkdir(exist_ok=True)

        # Deleting a file succeeds
        resp = self.client.post("/api/import/delete-file", json={"path": "to_delete.json"})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["ok"])
        self.assertFalse(fpath.exists())

        # Deleting non-existent file returns 400
        resp_missing = self.client.post("/api/import/delete-file", json={"path": "to_delete.json"})
        self.assertEqual(resp_missing.status_code, 400)

        # Deleting a directory returns 400
        resp_dir = self.client.post("/api/import/delete-file", json={"path": "subdir"})
        self.assertEqual(resp_dir.status_code, 400)

        # Traversal is blocked
        resp_trav = self.client.post("/api/import/delete-file", json={"path": "../outside.json"})
        self.assertEqual(resp_trav.status_code, 400)

    def test_api_import_jobs_and_view_listing(self):
        self._write_json("queued.json", [{"link": "https://example.com/q1"}])
        enq = self.client.post(
            "/api/import/enqueue",
            json={"path": "queued.json", "target": "links"},
        )
        self.assertEqual(enq.status_code, 200)

        resp_jobs = self.client.get("/api/import/jobs")
        self.assertEqual(resp_jobs.status_code, 200)
        data = resp_jobs.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["active_jobs"]), 1)
        self.assertEqual(data["active_jobs"][0]["subject"], "queued.json")

        resp_view = self.client.get("/import")
        self.assertEqual(resp_view.status_code, 200)
        html = resp_view.get_data(as_text=True)
        self.assertIn("Import Jobs", html)
        self.assertIn("queued.json", html)
