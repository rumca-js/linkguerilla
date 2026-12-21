"""
Unit and integration tests for Data Export:
- Config.get_export_dir() and DataExportRepository
"""

from datetime import datetime, time, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linkarchivetools.model.definitions import (
    AppLogging,
    BackgroundJob,
    BackgroundJobHistory,
    LinkDataModel,
)

from yafr.app import create_app
from yafr.config import Config
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from linkarchivetools.services.dataexport import DataExportService
from yafr.db import DataExportRepository, close_session, get_session
from yafr.workers.job_executor import JobExecutor

JOB_DATA_EXPORT = BackgroundJobService.JOB_DATA_EXPORT
from yafr.workers.jobs.export_jobs import ExportJobHandler
from yafr.workers.jobs.registry import create_default_registry


class TestExportConfigAndRepository(unittest.TestCase):
    """Tests for Config.get_export_dir(), JOB_DATA_EXPORT, and DataExportRepository."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.export_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_EXPORT_DIR": str(self.export_root)}
        )
        self.env_patcher.start()

        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key",
            }
        )
        self.session = get_session()
        self.repo = DataExportRepository(self.session)
        self.export_service = DataExportService(session=self.session)

    def tearDown(self):
        close_session()
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def test_config_get_export_dir_and_job_constant(self):
        self.assertEqual(Config.get_export_dir(), self.export_root)
        self.assertEqual(JOB_DATA_EXPORT, "data-export")

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("YAFR_EXPORT_DIR", None)
            default_dir = Config.get_export_dir()
            self.assertEqual(default_dir.name, "export")

    def test_data_export_repository_crud_and_queries(self):
        cfg1 = self.repo.create(
            local_path="daily_backup",
            export_data="daily",
            enabled=True,
            export_time=time(2, 30),
        )
        cfg2 = self.repo.create(
            local_path="manual_backup",
            export_data="notime",
            enabled=True,
            export_time=None,
        )
        cfg3 = self.repo.create(
            local_path="disabled_scheduled",
            export_data="yearly",
            enabled=False,
            export_time=time(4, 0),
        )
        self.repo.commit()

        self.assertIsNotNone(cfg1.id)
        fetched = self.repo.get_by_id(cfg1.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.local_path, "daily_backup")
        self.assertEqual(fetched.export_time, time(2, 30))

        all_items = self.repo.list_all()
        self.assertEqual([c.id for c in all_items], [cfg1.id, cfg2.id, cfg3.id])

        enabled_items = self.repo.list_enabled()
        self.assertEqual([c.id for c in enabled_items], [cfg1.id, cfg2.id])

        scheduled_items = self.repo.list_scheduled()
        self.assertEqual([c.id for c in scheduled_items], [cfg1.id])

        updated = self.repo.update(cfg2, export_data="yearly", enabled=False)
        self.repo.commit()
        self.assertEqual(updated.export_data, "yearly")
        self.assertFalse(updated.enabled)
        self.assertEqual([c.id for c in self.repo.list_enabled()], [cfg1.id])

        deleted = self.repo.delete(cfg3.id)
        self.repo.commit()
        self.assertTrue(deleted)
        self.assertIsNone(self.repo.get_by_id(cfg3.id))
        self.assertFalse(self.repo.delete(99999))


class TestExportService(unittest.TestCase):
    """Tests for ExportService and JsonEntryExporter."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.export_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_EXPORT_DIR": str(self.export_root)}
        )
        self.env_patcher.start()

        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key",
            }
        )
        self.session = get_session()
        self.repo = DataExportRepository(self.session)
        self.export_service = DataExportService(session=self.session)

    def tearDown(self):
        close_session()
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def _seed_entries(self):
        entries = [
            LinkDataModel(
                link="https://example.com/1",
                title="Entry 1",
                bookmarked=True,
                permanent=False,
                date_published=datetime(2024, 5, 10, 12, 0, tzinfo=timezone.utc),
            ),
            LinkDataModel(
                link="https://example.com/2",
                title="Entry 2",
                bookmarked=False,
                permanent=True,
                date_published=None,
                date_created=datetime(2025, 1, 15, 8, 30, tzinfo=timezone.utc),
            ),
            LinkDataModel(
                link="https://example.com/3",
                title="Entry 3",
                bookmarked=False,
                permanent=False,
                date_published=None,
                date_created=None,
            ),
        ]
        self.session.add_all(entries)
        self.session.commit()
        return entries

    def test_resolve_export_path_blocks_traversal_and_symlink_escape(self):
        with self.assertRaises(ValueError):
            self.export_service.resolve_export_path("../outside")
        with self.assertRaises(ValueError):
            self.export_service.resolve_export_path("/etc/passwd")

        outside = Path(self.temp_dir.name).parent / "outside_target"
        symlink = self.export_root / "escape_link"
        symlink.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.export_service.resolve_export_path("escape_link/sub")

    def test_notime_export_batched_and_empty_db(self):
        cfg = self.repo.create(local_path="flat_empty", export_data="notime")
        self.repo.commit()

        empty_summary = self.export_service.run_export(cfg)
        self.assertEqual(empty_summary["exported"], 0)
        self.assertEqual(empty_summary["files_written"], 1)
        empty_data = json.loads(
            (self.export_root / "flat_empty" / "entries.json").read_text("utf-8")
        )
        self.assertEqual(empty_data, [])

        self._seed_entries()
        cfg2 = self.repo.create(local_path="flat_all", export_data="notime")
        self.repo.commit()
        summary = self.export_service.run_export(cfg2, batch_size=2)
        self.assertEqual(summary["exported"], 3)
        self.assertEqual(summary["files_written"], 1)
        data = json.loads(
            (self.export_root / "flat_all" / "entries.json").read_text("utf-8")
        )
        self.assertEqual([item["title"] for item in data], ["Entry 1", "Entry 2", "Entry 3"])

    def test_yearly_and_daily_grouping_with_unknown_fallback(self):
        self._seed_entries()
        cfg_yearly = self.repo.create(local_path="by_year", export_data="yearly")
        cfg_daily = self.repo.create(local_path="by_day", export_data="daily")
        self.repo.commit()

        yearly_summary = self.export_service.run_export(cfg_yearly, batch_size=2)
        self.assertEqual(yearly_summary["exported"], 3)
        self.assertEqual(yearly_summary["buckets"], ["2024", "2025", "unknown"])
        self.assertEqual(
            len(json.loads((self.export_root / "by_year" / "2024" / "entries.json").read_text("utf-8"))),
            1,
        )
        self.assertEqual(
            len(json.loads((self.export_root / "by_year" / "2025" / "entries.json").read_text("utf-8"))),
            1,
        )
        self.assertEqual(
            len(json.loads((self.export_root / "by_year" / "unknown" / "entries.json").read_text("utf-8"))),
            1,
        )

        daily_summary = self.export_service.run_export(cfg_daily, batch_size=1)
        self.assertEqual(daily_summary["exported"], 3)
        self.assertEqual(
            daily_summary["buckets"],
            ["2024/05/2024-05-10", "2025/01/2025-01-15", "unknown"],
        )
        self.assertEqual(
            len(json.loads((self.export_root / "by_day" / "2024" / "05" / "2024-05-10" / "entries.json").read_text("utf-8"))),
            1,
        )
        self.assertEqual(
            len(json.loads((self.export_root / "by_day" / "2025" / "01" / "2025-01-15" / "entries.json").read_text("utf-8"))),
            1,
        )
        self.assertEqual(
            len(json.loads((self.export_root / "by_day" / "unknown" / "entries.json").read_text("utf-8"))),
            1,
        )

    def test_yearly_and_daily_can_share_target_directory(self):
        self._seed_entries()
        cfg_yearly = self.repo.create(local_path="shared", export_data="yearly")
        cfg_daily = self.repo.create(local_path="shared", export_data="daily")
        self.repo.commit()

        self.export_service.run_export(cfg_yearly)
        self.export_service.run_export(cfg_daily)

        self.assertTrue((self.export_root / "shared" / "2024" / "entries.json").is_file())
        self.assertTrue(
            (self.export_root / "shared" / "2024" / "05" / "2024-05-10" / "entries.json").is_file()
        )

    def test_bookmark_and_permanent_filters_and_unsupported_flags(self):
        self._seed_entries()
        cfg_bm = self.repo.create(
            local_path="bookmarks",
            export_data="notime",
            export_entries_bookmarks=True,
        )
        cfg_perm = self.repo.create(
            local_path="permanents",
            export_data="notime",
            export_entries_permanents=True,
        )
        cfg_warn = self.repo.create(
            local_path="with_warnings",
            export_data="notime",
            format_md=True,
        )
        self.repo.commit()

        res_bm = self.export_service.run_export(cfg_bm)
        self.assertEqual(res_bm["exported"], 1)

        res_perm = self.export_service.run_export(cfg_perm)
        self.assertEqual(res_perm["exported"], 1)

        res_warn = self.export_service.run_export(cfg_warn)
        self.assertEqual(res_warn["exported"], 3)
        self.assertTrue(any("format_md" in w for w in res_warn["errors"]))

        bad_type = self.repo.create(local_path="bad", export_type="git")
        with self.assertRaises(ValueError):
            self.export_service.run_export(bad_type)

        bad_fmt = self.repo.create(local_path="bad2", format_json=False)
        with self.assertRaises(ValueError):
            self.export_service.run_export(bad_fmt)


class TestExportJobAndScheduler(unittest.TestCase):
    """Tests for ExportJobHandler, registry, and daily export scheduling."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.export_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_EXPORT_DIR": str(self.export_root)}
        )
        self.env_patcher.start()

        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key",
            }
        )
        self.session = get_session()
        self.repo = DataExportRepository(self.session)
        self.export_service = DataExportService(session=self.session)

    def tearDown(self):
        close_session()
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def test_registry_and_handler_execution(self):
        registry = create_default_registry()
        handler = registry.get_handler(JOB_DATA_EXPORT)
        self.assertIsInstance(handler, ExportJobHandler)

        self.session.add(LinkDataModel(link="https://example.com/a", title="A"))
        cfg = self.repo.create(local_path="job_out", export_data="notime", enabled=True)
        self.repo.commit()

        job = BackgroundJob(job=JOB_DATA_EXPORT, subject=str(cfg.id), enabled=True)
        self.session.add(job)
        self.session.commit()

        result = handler.execute(job, self.session)
        self.assertTrue(result["success"])
        self.assertTrue(result["consume"])
        self.assertEqual(result["summary"]["exported"], 1)

        logs = self.session.query(AppLogging).all()
        self.assertTrue(any("Export completed" in (l.info_text or "") for l in logs))

    def test_handler_missing_and_disabled_config(self):
        handler = ExportJobHandler()

        missing_job = BackgroundJob(job=JOB_DATA_EXPORT, subject="99999", enabled=True)
        res_missing = handler.execute(missing_job, self.session)
        self.assertFalse(res_missing["success"])
        self.assertTrue(res_missing["consume"])

        disabled_cfg = self.repo.create(local_path="dis", enabled=False)
        self.repo.commit()
        dis_job = BackgroundJob(
            job=JOB_DATA_EXPORT, subject=str(disabled_cfg.id), enabled=True
        )
        res_dis = handler.execute(dis_job, self.session)
        self.assertTrue(res_dis["success"])
        self.assertTrue(res_dis["consume"])
        self.assertEqual(res_dis["status"], "skipped")

    def test_daily_scheduler_respects_time_and_deduplicates(self):
        cfg = self.repo.create(
            local_path="sched_out",
            export_data="daily",
            enabled=True,
            export_time=time(10, 0),
        )
        self.repo.commit()

        executor = JobExecutor(session=self.session)

        before_time = datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(
            executor.enqueue_scheduled_exports_if_needed(
                session=self.session, now=before_time
            ),
            0,
        )

        after_time = datetime(2026, 12, 8, 10, 15, tzinfo=timezone.utc)
        self.assertEqual(
            executor.enqueue_scheduled_exports_if_needed(
                session=self.session, now=after_time
            ),
            1,
        )
        # Second call while job is still pending must not duplicate
        self.assertEqual(
            executor.enqueue_scheduled_exports_if_needed(
                session=self.session, now=after_time
            ),
            0,
        )


class TestExportApi(unittest.TestCase):
    """Tests for /api/export/* endpoints."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.export_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_EXPORT_DIR": str(self.export_root)}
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

    def test_config_crud_and_validation(self):
        res_empty = self.client.get("/api/export/configs")
        self.assertEqual(res_empty.status_code, 200)
        self.assertEqual(res_empty.get_json()["configs"], [])

        bad_res = self.client.post(
            "/api/export/configs",
            json={"local_path": "../escape", "export_data": "notime"},
        )
        self.assertEqual(bad_res.status_code, 400)

        bad_time = self.client.post(
            "/api/export/configs",
            json={"local_path": "ok", "export_time": "25:99"},
        )
        self.assertEqual(bad_time.status_code, 400)

        create_res = self.client.post(
            "/api/export/configs",
            json={
                "local_path": "daily_out",
                "export_type": "local",
                "export_data": "daily",
                "export_time": "03:15",
                "enabled": True,
            },
        )
        self.assertEqual(create_res.status_code, 201)
        cfg = create_res.get_json()["config"]
        self.assertEqual(cfg["local_path"], "daily_out")
        self.assertEqual(cfg["export_time"], "03:15:00")

        upd_res = self.client.put(
            f"/api/export/configs/{cfg['id']}",
            json={"export_data": "yearly", "enabled": False},
        )
        self.assertEqual(upd_res.status_code, 200)
        self.assertEqual(upd_res.get_json()["config"]["export_data"], "yearly")
        self.assertFalse(upd_res.get_json()["config"]["enabled"])

        self.assertEqual(
            self.client.put("/api/export/configs/99999", json={"enabled": True}).status_code,
            404,
        )

        del_res = self.client.delete(f"/api/export/configs/{cfg['id']}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.get_json()["deleted_id"], cfg["id"])
        self.assertEqual(
            self.client.delete(f"/api/export/configs/{cfg['id']}").status_code,
            404,
        )

    def test_enqueue_files_and_download(self):
        c1 = self.client.post(
            "/api/export/configs",
            json={"local_path": "one", "enabled": True},
        ).get_json()["config"]
        c2 = self.client.post(
            "/api/export/configs",
            json={"local_path": "two", "enabled": False},
        ).get_json()["config"]

        # Disabled explicit config -> 400
        self.assertEqual(
            self.client.post("/api/export/enqueue", json={"config_id": c2["id"]}).status_code,
            400,
        )
        # Missing config -> 404
        self.assertEqual(
            self.client.post("/api/export/enqueue", json={"config_id": 99999}).status_code,
            404,
        )
        # Omit config_id -> enqueues all enabled (c1)
        enq_res = self.client.post("/api/export/enqueue", json={})
        self.assertEqual(enq_res.status_code, 201)
        jobs = enq_res.get_json()["jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["job_type"], JOB_DATA_EXPORT)
        self.assertEqual(jobs[0]["subject"], str(c1["id"]))

        # File listing and download
        sample_dir = self.export_root / "one"
        sample_dir.mkdir(parents=True, exist_ok=True)
        (sample_dir / "entries.json").write_text('[{"id": 1}]', encoding="utf-8")

        files_res = self.client.get("/api/export/files")
        self.assertEqual(files_res.status_code, 200)
        paths = [e["path"] for e in files_res.get_json()["entries"]]
        self.assertIn("one/entries.json", paths)

        dl_res = self.client.get("/api/export/download/one/entries.json")
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res.data.decode("utf-8"), '[{"id": 1}]')

        self.assertEqual(
            self.client.get("/api/export/download/../secret.txt").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/export/download/missing.json").status_code,
            404,
        )

    def test_export_view_renders(self):
        res = self.client.get("/export")
        self.assertEqual(res.status_code, 200)
        body = res.data.decode("utf-8")
        self.assertIn("Data Export", body)
        self.assertIn(str(self.export_root), body)

    def test_end_to_end_export_workflow(self):
        self.session.add_all(
            [
                LinkDataModel(
                    link="https://example.com/e2e-1",
                    title="E2E One",
                    date_published=datetime(2025, 6, 1, 10, 0, tzinfo=timezone.utc),
                ),
                LinkDataModel(
                    link="https://example.com/e2e-2",
                    title="E2E Two",
                    date_published=None,
                    date_created=None,
                ),
            ]
        )
        self.session.commit()

        cfg_res = self.client.post(
            "/api/export/configs",
            json={"local_path": "e2e_archive", "export_data": "daily", "enabled": True},
        )
        self.assertEqual(cfg_res.status_code, 201)
        cfg_id = cfg_res.get_json()["config"]["id"]

        enq_res = self.client.post("/api/export/enqueue", json={"config_id": cfg_id})
        self.assertEqual(enq_res.status_code, 201)

        executor = JobExecutor(session=self.session)
        job_result = executor.process_one(session=self.session)
        self.assertIsNotNone(job_result)
        self.assertTrue(job_result["success"])

        files_res = self.client.get("/api/export/files")
        self.assertEqual(files_res.status_code, 200)
        paths = [e["path"] for e in files_res.get_json()["entries"]]
        self.assertIn("e2e_archive/2025/06/2025-06-01/entries.json", paths)
        self.assertIn("e2e_archive/unknown/entries.json", paths)

        dl_1 = self.client.get(
            "/api/export/download/e2e_archive/2025/06/2025-06-01/entries.json"
        )
        self.assertEqual(dl_1.status_code, 200)
        payload_1 = json.loads(dl_1.data.decode("utf-8"))
        self.assertEqual(len(payload_1), 1)
        self.assertEqual(payload_1[0]["title"], "E2E One")

    def test_remote_path_crud_and_view(self):
        remote_url = "https://github.com/rumca-js/RSS-Link-Database-2026.git"
        res_create = self.client.post(
            "/api/export/configs",
            json={
                "local_path": "git_export",
                "remote_path": f"  {remote_url}  ",
                "export_data": "daily",
            },
        )
        self.assertEqual(res_create.status_code, 201)
        created = res_create.get_json()["config"]
        self.assertEqual(created["remote_path"], remote_url)

        res_bad = self.client.post(
            "/api/export/configs",
            json={"local_path": "bad_remote", "remote_path": 12345},
        )
        self.assertEqual(res_bad.status_code, 400)

        res_upd = self.client.put(
            f"/api/export/configs/{created['id']}",
            json={"remote_path": ""},
        )
        self.assertEqual(res_upd.status_code, 200)
        self.assertEqual(res_upd.get_json()["config"]["remote_path"], "")

        page_res = self.client.get("/export")
        self.assertEqual(page_res.status_code, 200)
        self.assertIn(b'id="export-remote-path"', page_res.data)

        # Simulate job completed and moved to BackgroundJobHistory today
        self.session.query(BackgroundJob).delete()
        self.session.add(
            BackgroundJobHistory(
                job=JOB_DATA_EXPORT,
                subject=str(cfg.id),
                date_created=datetime(2026, 12, 8, 10, 16, tzinfo=timezone.utc),
            )
        )
        self.session.commit()

        self.assertEqual(
            executor.enqueue_scheduled_exports_if_needed(
                session=self.session, now=after_time
            ),
            0,
        )


class TestExportApi(unittest.TestCase):
    """Tests for /api/export/* endpoints."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.export_root = Path(self.temp_dir.name).resolve()
        self.env_patcher = patch.dict(
            os.environ, {"YAFR_EXPORT_DIR": str(self.export_root)}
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

    def test_config_crud_and_validation(self):
        res_empty = self.client.get("/api/export/configs")
        self.assertEqual(res_empty.status_code, 200)
        self.assertEqual(res_empty.get_json()["configs"], [])

        bad_res = self.client.post(
            "/api/export/configs",
            json={"local_path": "../escape", "export_data": "notime"},
        )
        self.assertEqual(bad_res.status_code, 400)

        bad_time = self.client.post(
            "/api/export/configs",
            json={"local_path": "ok", "export_time": "25:99"},
        )
        self.assertEqual(bad_time.status_code, 400)

        create_res = self.client.post(
            "/api/export/configs",
            json={
                "local_path": "daily_out",
                "export_type": "local",
                "export_data": "daily",
                "export_time": "03:15",
                "enabled": True,
            },
        )
        self.assertEqual(create_res.status_code, 201)
        cfg = create_res.get_json()["config"]
        self.assertEqual(cfg["local_path"], "daily_out")
        self.assertEqual(cfg["export_time"], "03:15:00")

        upd_res = self.client.put(
            f"/api/export/configs/{cfg['id']}",
            json={"export_data": "yearly", "enabled": False},
        )
        self.assertEqual(upd_res.status_code, 200)
        self.assertEqual(upd_res.get_json()["config"]["export_data"], "yearly")
        self.assertFalse(upd_res.get_json()["config"]["enabled"])

        self.assertEqual(
            self.client.put("/api/export/configs/99999", json={"enabled": True}).status_code,
            404,
        )

        del_res = self.client.delete(f"/api/export/configs/{cfg['id']}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.get_json()["deleted_id"], cfg["id"])
        self.assertEqual(
            self.client.delete(f"/api/export/configs/{cfg['id']}").status_code,
            404,
        )

    def test_enqueue_files_and_download(self):
        c1 = self.client.post(
            "/api/export/configs",
            json={"local_path": "one", "enabled": True},
        ).get_json()["config"]
        c2 = self.client.post(
            "/api/export/configs",
            json={"local_path": "two", "enabled": False},
        ).get_json()["config"]

        # Disabled explicit config -> 400
        self.assertEqual(
            self.client.post("/api/export/enqueue", json={"config_id": c2["id"]}).status_code,
            400,
        )
        # Missing config -> 404
        self.assertEqual(
            self.client.post("/api/export/enqueue", json={"config_id": 99999}).status_code,
            404,
        )
        # Omit config_id -> enqueues all enabled (c1)
        enq_res = self.client.post("/api/export/enqueue", json={})
        self.assertEqual(enq_res.status_code, 201)
        jobs = enq_res.get_json()["jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["job_type"], JOB_DATA_EXPORT)
        self.assertEqual(jobs[0]["subject"], str(c1["id"]))

        # File listing and download
        sample_dir = self.export_root / "one"
        sample_dir.mkdir(parents=True, exist_ok=True)
        (sample_dir / "entries.json").write_text('[{"id": 1}]', encoding="utf-8")

        files_res = self.client.get("/api/export/files")
        self.assertEqual(files_res.status_code, 200)
        paths = [e["path"] for e in files_res.get_json()["entries"]]
        self.assertIn("one/entries.json", paths)

        dl_res = self.client.get("/api/export/download/one/entries.json")
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res.data.decode("utf-8"), '[{"id": 1}]')

        self.assertEqual(
            self.client.get("/api/export/download/../secret.txt").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/export/download/missing.json").status_code,
            404,
        )

    def test_export_view_renders(self):
        res = self.client.get("/export")
        self.assertEqual(res.status_code, 200)
        body = res.data.decode("utf-8")
        self.assertIn("Data Export", body)
        self.assertIn(str(self.export_root), body)

    def test_end_to_end_export_workflow(self):
        self.session.add_all(
            [
                LinkDataModel(
                    link="https://example.com/e2e-1",
                    title="E2E One",
                    date_published=datetime(2025, 6, 1, 10, 0, tzinfo=timezone.utc),
                ),
                LinkDataModel(
                    link="https://example.com/e2e-2",
                    title="E2E Two",
                    date_published=None,
                    date_created=None,
                ),
            ]
        )
        self.session.commit()

        cfg_res = self.client.post(
            "/api/export/configs",
            json={"local_path": "e2e_archive", "export_data": "daily", "enabled": True},
        )
        self.assertEqual(cfg_res.status_code, 201)
        cfg_id = cfg_res.get_json()["config"]["id"]

        enq_res = self.client.post("/api/export/enqueue", json={"config_id": cfg_id})
        self.assertEqual(enq_res.status_code, 201)

        executor = JobExecutor(session=self.session)
        job_result = executor.process_one(session=self.session)
        self.assertIsNotNone(job_result)
        self.assertTrue(job_result["success"])

        files_res = self.client.get("/api/export/files")
        self.assertEqual(files_res.status_code, 200)
        paths = [e["path"] for e in files_res.get_json()["entries"]]
        self.assertIn("e2e_archive/2025/06/2025-06-01/entries.json", paths)
        self.assertIn("e2e_archive/unknown/entries.json", paths)

        dl_1 = self.client.get(
            "/api/export/download/e2e_archive/2025/06/2025-06-01/entries.json"
        )
        self.assertEqual(dl_1.status_code, 200)
        payload_1 = json.loads(dl_1.data.decode("utf-8"))
        self.assertEqual(len(payload_1), 1)
        self.assertEqual(payload_1[0]["title"], "E2E One")

    def test_remote_path_crud_and_view(self):
        remote_url = "https://github.com/rumca-js/RSS-Link-Database-2026.git"
        res_create = self.client.post(
            "/api/export/configs",
            json={
                "local_path": "git_export",
                "remote_path": f"  {remote_url}  ",
                "export_data": "daily",
            },
        )
        self.assertEqual(res_create.status_code, 201)
        created = res_create.get_json()["config"]
        self.assertEqual(created["remote_path"], remote_url)

        res_bad = self.client.post(
            "/api/export/configs",
            json={"local_path": "bad_remote", "remote_path": 12345},
        )
        self.assertEqual(res_bad.status_code, 400)

        res_upd = self.client.put(
            f"/api/export/configs/{created['id']}",
            json={"remote_path": ""},
        )
        self.assertEqual(res_upd.status_code, 200)
        self.assertEqual(res_upd.get_json()["config"]["remote_path"], "")

        page_res = self.client.get("/export")
        self.assertEqual(page_res.status_code, 200)
        self.assertIn(b'id="export-remote-path"', page_res.data)
