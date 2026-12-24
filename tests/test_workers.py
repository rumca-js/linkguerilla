"""
Unit and integration tests for background task execution and JobExecutor.
"""

from datetime import datetime, timedelta, timezone
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from sqlalchemy import select
from linkarchivetools.model.definitions import (
    BackgroundJob,
    BackgroundJobHistory,
    LinkDataModel,
    SearchHistory,
    SocialData,
    SourcesTable,
)
from yafr.app import create_app
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from yafr.db import (
    BlockEntryRepository,
    EntryRepository,
    HistoryRepository,
    JobRepository,
    RulesRepository,
    SourceRepository,
    close_session,
    get_session,
    init_db,
)
from linkarchivetools.services.backgroundjobs import BackgroundJobService

JOB_LINK_DOWNLOAD_SOCIAL = BackgroundJobService.JOB_LINK_DOWNLOAD_SOCIAL
from yafr.workers.job_executor import JobExecutor


class TestJobExecutor(unittest.TestCase):
    """
    Test suite for JobExecutor sequential execution and task dispatching.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-workers",
            }
        )
        self.session = get_session()
        self.job_repo = JobRepository(self.session)
        self.source_repo = SourceRepository(self.session)
        self.entry_repo = EntryRepository(self.session)
        self.history_repo = HistoryRepository(self.session)
        self.config_repo = ConfigurationEntryService(session=self.session)
        self.rules_repo = RulesRepository(self.session)
        self.block_repo = BlockEntryRepository(self.session)

    def tearDown(self):
        close_session()

    def test_gateway_initialization_requires_enabled_configuration(self):
        """Gateways are populated only when enabled in configuration."""
        from linkarchivetools.model.definitions import Gateway

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        self.config_repo.update({"enable_gateways": False})
        self.session.commit()

        self.assertFalse(executor.initialize_gateways())
        self.assertEqual(self.session.query(Gateway).count(), 0)

        self.config_repo.update({"enable_gateways": True})
        self.session.commit()
        self.assertTrue(executor.initialize_gateways())
        self.assertGreater(self.session.query(Gateway).count(), 0)

        self.assertFalse(executor.initialize_gateways())

    def test_gateways_remain_empty_when_feature_is_enabled_if_already_populated(self):
        """Startup leaves existing gateway data intact and avoids reseeding."""
        from linkarchivetools.model.definitions import Gateway
        from yafr.db.gateway_repository import GatewayRepository

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        self.config_repo.update({"enable_gateways": True})
        self.session.commit()
        gateway_repo = GatewayRepository(self.session)
        gateway_repo.add_gateway("https://custom.example", "other")

        self.assertFalse(executor.initialize_gateways())
        self.assertEqual(self.session.query(Gateway).count(), 1)
        self.assertIsNotNone(gateway_repo.get_by_link("https://custom.example"))

    def test_process_cleanup_job(self):
        """JobExecutor processes cleanup task and archives it to history."""
        # Seed searches exceeding limit
        for i in range(10):
            self.history_repo.add_search(f"query_{i}")

        job = self.job_repo.enqueue_job(
            job="cleanup",
            subject="system",
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["processed"])
        self.assertEqual(result["job_id"], job.id)
        self.assertTrue(result["success"])

        # Job must be deleted from queue and present in history
        self.assertIsNone(self.job_repo.get_by_id(BackgroundJob, job.id))
        history_entry = (
            self.session.execute(
                select(BackgroundJobHistory).where(
                    BackgroundJobHistory.job == "cleanup"
                )
            )
            .scalars()
            .first()
        )
        self.assertIsNotNone(history_entry)

    def test_process_link_update_data_job(self):
        """JobExecutor processes link-update-data task and updates title, description, and timestamp."""
        entry = self.entry_repo.add_entry(
            link="https://example.com/item",
            title="Old Item",
            description="Old Description",
        )
        entry_id = entry.id

        job = self.job_repo.enqueue_job(
            job="link-update-data",
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        pub_date = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_handler = MagicMock()
            mock_handler.get_title.return_value = "Updated Web Title"
            mock_handler.get_description.return_value = "Updated Web Description"
            mock_handler.get_date_published.return_value = pub_date
            mock_handler.get_author.return_value = "Updated Author"
            mock_client.url_handler = mock_handler
            mock_client.get_title.return_value = "Updated Web Title"
            mock_client.get_description.return_value = "Updated Web Description"
            mock_client.get_date_published.return_value = pub_date
            mock_client.get_author.return_value = "Updated Author"
            mock_client.get_response.return_value = MagicMock(is_valid=lambda: True)
            mock_client.is_valid.return_value = True
            mock_client.get_status_code.return_value = 200
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])
        self.assertEqual(result["job_id"], job.id)

        # Verify entry properties updated in database
        updated_entry = self.entry_repo.get_by_id(entry_id)
        self.assertEqual(updated_entry.title, "Updated Web Title")
        self.assertEqual(updated_entry.description, "Updated Web Description")
        self.assertEqual(updated_entry.date_published, pub_date)
        self.assertEqual(updated_entry.author, "Updated Author")
        self.assertEqual(updated_entry.status_code, 200)
        self.assertIsNone(updated_entry.date_dead_since)
        self.assertIsNotNone(updated_entry.date_update_last)

        # Job completed and archived
        self.assertIsNone(self.job_repo.get_by_id(BackgroundJob, job.id))

    def test_process_link_update_data_job_dead_link(self):
        """When link fetch fails, date_dead_since timestamp is recorded."""
        entry = self.entry_repo.add_entry(
            link="https://example.com/dead-link",
            title="Dead Link Entry",
        )
        entry_id = entry.id
        self.assertIsNone(entry.date_dead_since)

        job = self.job_repo.enqueue_job(
            job="link-update-data",
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_response.return_value = None
            mock_client.is_valid.return_value = False
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        # Worker handled the dead link
        updated_entry = self.entry_repo.get_by_id(entry_id)
        self.assertIsNotNone(updated_entry.date_dead_since)

    def test_process_link_update_data_job_deletes_when_blocked_by_entry_rule(self):
        """When link-update-data runs on an entry matching a blocking EntryRule, entry is deleted."""
        entry = self.entry_repo.add_entry(
            link="https://spammy-site.com/offer",
            title="Spam Offer",
        )
        entry_id = entry.id

        # Add EntryRule with block=True matching this domain
        self.rules_repo.add_rule(
            rule_name="Block Spammy",
            trigger_rule_url=r".*spammy-site\.com.*",
            block=True,
            priority=1,
            enabled=True,
        )

        job = self.job_repo.enqueue_job(
            job="link-update-data",
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_title.return_value = "Spam Offer"
            mock_client.get_description.return_value = "Buy now"
            mock_client.get_response.return_value = MagicMock(is_valid=lambda: True)
            mock_client.is_valid.return_value = True
            mock_client.get_status_code.return_value = 200
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])

        # Entry should have been deleted from DB
        self.assertIsNone(self.entry_repo.get_by_id(entry_id))

    def test_process_link_update_data_job_deletes_when_blocked_by_block_entry(self):
        """When link-update-data runs on an entry matching a BlockEntry pattern, entry is deleted."""
        entry = self.entry_repo.add_entry(
            link="https://tracker.badware.org/download/payload.exe",
            title="Download Payload",
        )
        entry_id = entry.id

        # Add BlockEntry whose url matches part of the entry link
        self.block_repo.add_entry("badware.org")

        job = self.job_repo.enqueue_job(
            job="link-update-data",
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_title.return_value = "Download Payload"
            mock_client.get_description.return_value = "Malware"
            mock_client.get_response.return_value = MagicMock(is_valid=lambda: True)
            mock_client.is_valid.return_value = True
            mock_client.get_status_code.return_value = 200
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])

        # Entry should have been deleted from DB
        self.assertIsNone(self.entry_repo.get_by_id(entry_id))

    def test_process_link_download_social_job(self):
        """JobExecutor processes link-download-social task and stores data in socialdata table."""
        entry = self.entry_repo.add_entry(
            link="https://example.com/social-entry",
            title="Social Test",
        )
        entry_id = entry.id

        job = self.job_repo.enqueue_job(
            job=JOB_LINK_DOWNLOAD_SOCIAL,
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_social_properties.return_value = {
                "rating": 4.8,
                "thumbs_up": 120,
                "thumbs_down": 5,
                "view_count": 3500,
                "upvote_ratio": 0.96,
                "upvote_diff": 115,
                "upvote_view_ratio": 0.034,
                "stars": None,
                "followers_count": 1000,
            }
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])

        social = self.entry_repo.get_social_data(entry_id)
        self.assertIsNotNone(social)
        self.assertEqual(social.thumbs_up, 120)
        self.assertEqual(social.thumbs_down, 5)
        self.assertEqual(social.view_count, 3500)
        self.assertEqual(social.upvote_diff, 115)
        self.assertEqual(social.followers_count, 1000)
        self.assertIsNotNone(social.date_updated)

    def test_job_download_social_with_social_data_object(self):
        """JOB_LINK_DOWNLOAD_SOCIAL correctly parses and saves webtoolkit.SocialData objects."""
        from webtoolkit import SocialData

        entry = self.entry_repo.add_entry(
            link="https://example.com/social-dataclass",
            title="Social Data Test",
        )
        entry_id = entry.id
        self.job_repo.enqueue_job(
            job=JOB_LINK_DOWNLOAD_SOCIAL,
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_social_properties.return_value = SocialData(
                thumbs_up=250,
                view_count=50000,
                rating=4.9,
                stars=5.0,
                followers_count=12000,
            )
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])

        social = self.entry_repo.get_social_data(entry_id)
        self.assertIsNotNone(social)
        self.assertEqual(social.thumbs_up, 250)
        self.assertEqual(social.view_count, 50000)
        self.assertEqual(social.rating, 4.9)
        self.assertEqual(social.followers_count, 12000)
        self.assertIsNotNone(social.date_updated)

    def test_job_download_social_with_empty_metrics_does_not_create_record(self):
        """JOB_LINK_DOWNLOAD_SOCIAL does not create a DB record if no metrics are populated."""
        from webtoolkit import SocialData

        entry = self.entry_repo.add_entry(
            link="https://example.com/no-social-metrics",
            title="No Metrics Test",
        )
        entry_id = entry.id
        self.job_repo.enqueue_job(
            job=JOB_LINK_DOWNLOAD_SOCIAL,
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_social_properties.return_value = SocialData()
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])

        social = self.entry_repo.get_social_data(entry_id)
        self.assertIsNone(social)

    def test_job_download_social_with_errors_logs_warning_and_succeeds(self):
        """JOB_LINK_DOWNLOAD_SOCIAL logs a warning if errors exist and saves available metrics."""
        from webtoolkit import SocialData

        entry = self.entry_repo.add_entry(
            link="https://example.com/partial-social-err",
            title="Partial Err Test",
        )
        entry_id = entry.id
        self.job_repo.enqueue_job(
            job=JOB_LINK_DOWNLOAD_SOCIAL,
            subject=str(entry_id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_social_properties.return_value = SocialData(
                thumbs_up=45,
                errors=["Twitter API rate limited"],
            )
            mock_webtools_cls.return_value = mock_client

            with self.assertLogs("yafr.workers.jobs.link_jobs", level="WARNING") as cm:
                result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertTrue(result["success"])
        self.assertTrue(any("Twitter API rate limited" in msg for msg in cm.output))

        social = self.entry_repo.get_social_data(entry_id)
        self.assertIsNotNone(social)
        self.assertEqual(social.thumbs_up, 45)

    def test_enqueue_outdated_jobs(self):
        """enqueue_outdated_jobs enqueues process-source jobs for outdated sources."""
        source = self.source_repo.add_source(
            url="https://example.com/outdated_feed.xml",
            title="Outdated Feed For Queue",
            source_type="RSS",
            enabled=True,
        )
        self.source_repo.update_operational_data(
            source.id,
            date_fetched=datetime.now(timezone.utc) - timedelta(hours=2),
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_outdated_jobs(session=self.session)

        self.assertGreaterEqual(enqueued, 1)
        pending_job = self.session.execute(
            select(BackgroundJob).where(
                BackgroundJob.job == "process-source",
                BackgroundJob.subject == str(source.id),
            )
        ).scalar_one_or_none()
        self.assertIsNotNone(pending_job)

    def test_process_source_job_success(self):
        """JobExecutor processes process-source task for an existing source."""
        source = self.source_repo.add_source(
            url="https://example.com/rss",
            title="Sample RSS",
            source_type="RSS",
            enabled=True,
        )

        job = self.job_repo.enqueue_job(
            job="process-source",
            subject=str(source.id),
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)

        with patch(
            "yafr.services.source_service.SourceService.fetch_source"
        ) as mock_fetch:
            mock_fetch.return_value = {
                "success": True,
                "status": "completed",
                "message": "Fetched 5 entries",
            }
            result = executor.process_one(session=self.session)

            self.assertTrue(result["success"])
            self.assertEqual(result["job_id"], job.id)
            mock_fetch.assert_called_once_with(source.id, session=self.session)

        # Job completed and archived
        self.assertIsNone(self.job_repo.get_by_id(BackgroundJob, job.id))

    def test_process_source_job_failure_retry(self):
        """Job failure records error and consumes job after reaching max_retries when consume is True."""
        job = self.job_repo.enqueue_job(
            job="process-source",
            subject="99999",  # Non-existent source ID
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(
            session=self.session, max_retries=2, auto_refresh_sources=False
        )

        # First failure
        res1 = executor.process_one(session=self.session)
        self.assertFalse(res1["success"])
        updated_job = self.job_repo.get_by_id(BackgroundJob, job.id)
        self.assertEqual(updated_job.errors, 1)
        self.assertTrue(updated_job.enabled)

        # Second failure -> reaches max_retries=2 -> consumed (archived and removed)
        res2 = executor.process_one(session=self.session)
        self.assertFalse(res2["success"])
        updated_job = self.job_repo.get_by_id(BackgroundJob, job.id)
        self.assertIsNone(updated_job)

        # No more pending jobs (consumed job is removed)
        res3 = executor.process_one(session=self.session)
        self.assertIsNone(res3)

    def test_job_processing_paused_when_webtools_inactive(self):
        """When WebTools is inactive, job_executor pauses processing and does not execute jobs."""
        from unittest.mock import patch

        job = self.job_repo.enqueue_job(
            job="process-source",
            subject="99999",
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(
            session=self.session, max_retries=2, auto_refresh_sources=False
        )

        with patch(
            "yafr.services.webtools_service.WebToolsWrapper.is_status_active",
            return_value=False,
        ):
            res = executor.process_one(session=self.session)
            self.assertIsNone(res)
            # Job was not executed or modified
            j = self.job_repo.get_by_id(BackgroundJob, job.id)
            self.assertEqual(j.errors, 0)
            self.assertTrue(j.enabled)

    def test_job_disabled_after_max_retries_when_consume_false(self):
        """When job returns consume=False, job is disabled after max_retries rather than consumed."""
        from unittest.mock import patch

        job = self.job_repo.enqueue_job(
            job="process-source",
            subject="99999",
            priority=1,
            enabled=True,
        )

        executor = JobExecutor(
            session=self.session, max_retries=2, auto_refresh_sources=False
        )

        with patch(
            "yafr.workers.jobs.source_jobs.ProcessSourceJobHandler.execute"
        ) as mock_exec:
            mock_exec.return_value = {
                "success": False,
                "consume": False,
                "status": "error",
                "error": "Temporary failure without consume",
            }
            # First failure
            executor.process_one(session=self.session)
            j1 = self.job_repo.get_by_id(BackgroundJob, job.id)
            self.assertEqual(j1.errors, 1)
            self.assertTrue(j1.enabled)

            # Second failure -> disabled because consume=False
            executor.process_one(session=self.session)
            j2 = self.job_repo.get_by_id(BackgroundJob, job.id)
            self.assertIsNotNone(j2)
            self.assertEqual(j2.errors, 2)
            self.assertFalse(j2.enabled)

    def test_disabled_source_job_does_not_block_outdated_source_enqueue(self):
        """Disabled process-source jobs in queue do not block enqueue_outdated_source_jobs."""
        # Add a disabled process-source job
        self.job_repo.enqueue_job(
            job="process-source",
            subject="123",
            priority=5,
            enabled=False,
        )
        # Add an outdated source
        src = self.source_repo.add_source(
            url="https://example.com/outdated2.xml",
            title="Outdated Feed 2",
            source_type="RSS",
            enabled=True,
        )
        self.source_repo.update_operational_data(
            src.id,
            date_fetched=datetime.now(timezone.utc) - timedelta(hours=3),
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_outdated_source_jobs(session=self.session)
        self.assertEqual(enqueued, 1)

    def test_empty_queue_fallback_to_outdated_source(self):
        """When queue is empty, enqueues process-source jobs for outdated sources and processes the first."""
        source = self.source_repo.add_source(
            url="https://example.com/outdated.xml",
            title="Outdated Feed",
            source_type="RSS",
            enabled=True,
        )
        self.source_repo.update_operational_data(
            source.id,
            date_fetched=datetime.now(timezone.utc) - timedelta(hours=3),
        )

        executor = JobExecutor(session=self.session, auto_refresh_sources=True)

        with patch(
            "yafr.services.source_service.SourceService.fetch_source"
        ) as mock_fetch:
            mock_fetch.return_value = {
                "success": True,
                "status": "completed",
                "message": "Auto-refreshed",
            }
            result = executor.process_one(session=self.session)

            self.assertIsNotNone(result)
            self.assertEqual(result["job_type"], "process-source")
            self.assertEqual(result["subject"], str(source.id))
            self.assertTrue(result["success"])
            self.assertIsNotNone(result["job_id"])
            mock_fetch.assert_called_once_with(source.id, session=self.session)

    def test_outdated_sources_all_enqueued_and_processed_sequentially(self):
        """When multiple sources are outdated, jobs are created 1-by-1 and processed one after another."""
        sources = []
        for i in range(3):
            src = self.source_repo.add_source(
                url=f"https://example.com/feed_{i}.xml",
                title=f"Feed {i}",
                source_type="RSS",
                enabled=True,
            )
            self.source_repo.update_operational_data(
                src.id,
                date_fetched=datetime.now(timezone.utc) - timedelta(hours=2),
            )
            sources.append(src)

        executor = JobExecutor(session=self.session, auto_refresh_sources=True)

        with patch(
            "yafr.services.source_service.SourceService.fetch_source"
        ) as mock_fetch:

            def fake_fetch(source_id, session=None):
                self.source_repo.update_operational_data(
                    source_id, date_fetched=datetime.now(timezone.utc)
                )
                return {
                    "success": True,
                    "status": "completed",
                    "message": "OK",
                }

            mock_fetch.side_effect = fake_fetch

            # 1. First process_one: enqueues 1st outdated source and processes it
            res1 = executor.process_one(session=self.session)
            self.assertTrue(res1["success"])
            self.assertEqual(res1["job_type"], "process-source")
            self.assertEqual(res1["subject"], str(sources[0].id))
            # Completed job is archived to history, queue remains lean
            self.assertEqual(self.job_repo.count_jobs(), 0)

            # 2. Second process_one: enqueues 2nd outdated source and processes it
            res2 = executor.process_one(session=self.session)
            self.assertTrue(res2["success"])
            self.assertEqual(res2["subject"], str(sources[1].id))
            self.assertEqual(self.job_repo.count_jobs(), 0)

            # 3. Third process_one: enqueues 3rd outdated source and processes it
            res3 = executor.process_one(session=self.session)
            self.assertTrue(res3["success"])
            self.assertEqual(res3["subject"], str(sources[2].id))
            self.assertEqual(self.job_repo.count_jobs(), 0)

            # 4. Fourth process_one: no more outdated sources, returns None
            res4 = executor.process_one(session=self.session)
            self.assertIsNone(res4)

            self.assertEqual(mock_fetch.call_count, 3)

    def test_enqueue_outdated_entry_jobs_respects_number_of_update_entries(self):
        """enqueue_outdated_entry_jobs respects number_of_update_entries and uses date_update_last."""
        now = datetime.now(timezone.utc)
        # Entry 1: date_update_last = None (oldest)
        e1 = self.entry_repo.add_entry(link="https://example.com/item1", title="Item 1")
        e1.date_update_last = None

        # Entry 2: date_update_last = 2 days ago
        e2 = self.entry_repo.add_entry(link="https://example.com/item2", title="Item 2")
        e2.date_update_last = now - timedelta(days=2)

        # Entry 3: date_update_last = 1 day ago
        e3 = self.entry_repo.add_entry(link="https://example.com/item3", title="Item 3")
        e3.date_update_last = now - timedelta(days=1)

        # Entry 4: date_update_last = 1 hour ago
        e4 = self.entry_repo.add_entry(link="https://example.com/item4", title="Item 4")
        e4.date_update_last = now - timedelta(hours=1)
        self.session.commit()

        # Set number_of_update_entries = 2 in config
        config = self.config_repo.get()
        config.number_of_update_entries = 2
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_outdated_entry_jobs(session=self.session)

        # Exactly 2 jobs enqueued for the 2 oldest entries (e1 and e2)
        self.assertEqual(enqueued, 2)
        enqueued_subjects = list(
            self.session.execute(
                select(BackgroundJob.subject).where(
                    BackgroundJob.job == "link-update-data",
                    BackgroundJob.enabled == True,
                )
            )
            .scalars()
            .all()
        )
        self.assertIn(str(e1.id), enqueued_subjects)
        self.assertIn(str(e2.id), enqueued_subjects)
        self.assertNotIn(str(e3.id), enqueued_subjects)
        self.assertNotIn(str(e4.id), enqueued_subjects)

        # Running again does not create duplicate jobs
        enqueued_again = executor.enqueue_outdated_entry_jobs(session=self.session)
        self.assertEqual(enqueued_again, 0)

    def test_enqueue_outdated_entry_jobs_respects_days_to_check_std_entries(self):
        """enqueue_outdated_entry_jobs only enqueues entries older than days_to_check_std_entries."""
        now = datetime.now(timezone.utc)
        # Entry 1: None (never updated, must be enqueued)
        e1 = self.entry_repo.add_entry(
            link="https://example.com/check-none", title="Check None"
        )
        e1.date_update_last = None

        # Entry 2: 7 days ago (> 5 days, must be enqueued)
        e2 = self.entry_repo.add_entry(
            link="https://example.com/check-old", title="Check Old"
        )
        e2.date_update_last = now - timedelta(days=7)

        # Entry 3: 3 days ago (< 5 days, must NOT be enqueued)
        e3 = self.entry_repo.add_entry(
            link="https://example.com/check-recent", title="Check Recent"
        )
        e3.date_update_last = now - timedelta(days=3)

        # Entry 4: 1 hour ago (< 5 days, must NOT be enqueued)
        e4 = self.entry_repo.add_entry(
            link="https://example.com/check-fresh", title="Check Fresh"
        )
        e4.date_update_last = now - timedelta(hours=1)
        self.session.commit()

        # Set days_to_check_std_entries = 5 in config
        config = self.config_repo.get()
        config.number_of_update_entries = 10
        config.days_to_check_std_entries = 5
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_outdated_entry_jobs(session=self.session)

        self.assertEqual(enqueued, 2)
        enqueued_subjects = list(
            self.session.execute(
                select(BackgroundJob.subject).where(
                    BackgroundJob.job == "link-update-data",
                    BackgroundJob.enabled == True,
                )
            )
            .scalars()
            .all()
        )
        self.assertIn(str(e1.id), enqueued_subjects)
        self.assertIn(str(e2.id), enqueued_subjects)
        self.assertNotIn(str(e3.id), enqueued_subjects)
        self.assertNotIn(str(e4.id), enqueued_subjects)

    def test_process_outdated_entry_respects_days_to_check_std_entries(self):
        """_process_outdated_entry respects days_to_check_std_entries threshold."""
        now = datetime.now(timezone.utc)
        e = self.entry_repo.add_entry(
            link="https://example.com/item-3days", title="3 Days Ago"
        )
        e.date_update_last = now - timedelta(days=3)
        self.session.commit()

        config = self.config_repo.get()
        config.days_to_check_std_entries = 5
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        # Entry is 3 days old, threshold is 5 days -> should return None
        res_skipped = executor._process_outdated_entry(self.session)
        self.assertIsNone(res_skipped)

        # If threshold is lowered to 2 days -> should update entry
        config.days_to_check_std_entries = 2
        self.session.commit()

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_title.return_value = "Refreshed Title"
            mock_client.get_description.return_value = "Refreshed Desc"
            mock_client.get_date_published.return_value = None
            mock_client.get_author.return_value = None
            mock_client.get_response.return_value = MagicMock(is_valid=lambda: True)
            mock_client.is_valid.return_value = True
            mock_client.get_status_code.return_value = 200
            mock_webtools_cls.return_value = mock_client

            res_updated = executor._process_outdated_entry(self.session)

        self.assertIsNotNone(res_updated)
        self.assertTrue(res_updated["success"])
        self.assertEqual(res_updated["subject"], str(e.id))

    def test_empty_queue_fallback_to_outdated_entry(self):
        """When queue is empty and no outdated sources exist, enqueues link-update-data and updates oldest entry."""
        e = self.entry_repo.add_entry(
            link="https://example.com/old-entry", title="Old Entry"
        )
        e.date_update_last = None
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=True)

        with patch("yafr.workers.jobs.link_jobs.WebToolsWrapper") as mock_webtools_cls:
            mock_client = MagicMock()
            mock_client.get_title.return_value = "Updated Entry Title"
            mock_client.get_description.return_value = "Updated Entry Description"
            mock_client.get_date_published.return_value = None
            mock_client.get_author.return_value = None
            mock_client.get_response.return_value = MagicMock(is_valid=lambda: True)
            mock_client.is_valid.return_value = True
            mock_client.get_status_code.return_value = 200
            mock_webtools_cls.return_value = mock_client

            result = executor.process_one(session=self.session)

        self.assertIsNotNone(result)
        self.assertEqual(result["job_type"], "link-update-data")
        self.assertEqual(result["subject"], str(e.id))
        self.assertTrue(result["success"])

        # Check date_update_last was updated to now
        refreshed_entry = self.entry_repo.get_by_id(e.id)
        self.assertIsNotNone(refreshed_entry.date_update_last)
        self.assertEqual(refreshed_entry.title, "Updated Entry Title")

    def test_run_loop_with_max_jobs(self):
        """run_loop terminates cleanly after executing max_jobs."""
        self.job_repo.enqueue_job(job="cleanup", subject="1")
        self.job_repo.enqueue_job(job="cleanup", subject="2")
        self.job_repo.enqueue_job(job="cleanup", subject="3")

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executed = executor.run_loop(interval=0.01, max_jobs=2)

        self.assertEqual(executed, 2)
        self.assertEqual(self.job_repo.count_jobs(), 1)

    def test_fix_database_schema_at_worker_startup(self):
        """JobExecutor.fix_database_schema repairs database schema at startup."""
        executor = JobExecutor(
            session=self.session,
            auto_refresh_sources=False,
            fix_schema_on_startup=True,
        )
        res = executor.fix_database_schema(reapply_defaults=True)
        self.assertTrue(res.get("success", False))
        self.assertIn("fixed_count", res)


class TestProcessJobsScriptCLI(unittest.TestCase):
    """
    Test suite for process_jobs.py standalone CLI entrypoint.
    """

    def test_process_jobs_cli_help(self):
        """process_jobs.py --help exits with 0."""
        cmd = [sys.executable, "process_jobs.py", "--help"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Background Task Processor", result.stdout)
        self.assertIn("--once", result.stdout)
        self.assertIn("--interval", result.stdout)

    def test_process_jobs_cli_once_mode(self):
        """process_jobs.py --once processes one job and terminates with code 0."""
        with tempfile.NamedTemporaryFile(suffix=".db") as temp_db:
            init_db(temp_db.name, sync_schema=True)
            sess = get_session()
            repo = JobRepository(sess)
            repo.enqueue_job(job="cleanup", subject="cli-test", priority=1)
            close_session()

            cmd = [
                sys.executable,
                "process_jobs.py",
                "--db",
                temp_db.name,
                "--once",
                "--no-refresh-sources",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("[OK]", result.stdout)
            self.assertIn("cleanup", result.stdout)


class TestModularJobHandlersAndRegistry(unittest.TestCase):
    """
    Test suite for modular background job handlers and JobRegistry.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-modular-jobs",
            }
        )
        self.session = get_session()
        self.entry_repo = EntryRepository(self.session)
        self.job_repo = JobRepository(self.session)

    def tearDown(self):
        close_session()

    def test_custom_handler_registration(self):
        """JobRegistry allows registering custom job handlers for new job types."""
        from yafr.workers.jobs import BaseJobHandler, JobRegistry

        class CustomExportJobHandler(BaseJobHandler):
            job_types = ("custom-export",)

            def execute(self, job, session):
                return {
                    "success": True,
                    "status": "completed",
                    "message": f"Exported {job.subject}",
                }

        registry = JobRegistry()
        custom_handler = CustomExportJobHandler()
        registry.register(custom_handler)

        self.assertIs(registry.get_handler("custom-export"), custom_handler)

        # Test execution via JobExecutor with custom registry
        job = self.job_repo.enqueue_job(job="custom-export", subject="data.json")
        executor = JobExecutor(
            session=self.session, registry=registry, auto_refresh_sources=False
        )
        result = executor.process_one(session=self.session)

        self.assertTrue(result["success"])
        self.assertEqual(result["message"], "Exported data.json")


class TestCleanupJobRetention(unittest.TestCase):
    """
    Tests for CleanupJobHandler entry removal logic and daily scheduling.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-cleanup-retention",
            }
        )
        self.session = get_session()
        self.job_repo = JobRepository(self.session)
        self.entry_repo = EntryRepository(self.session)
        self.config_repo = ConfigurationEntryService(session=self.session)

    def tearDown(self):
        close_session()

    def _add_entry(
        self,
        link: str,
        date_published=None,
        date_created=None,
        date_dead_since=None,
        permanent: bool = False,
        bookmarked: bool = False,
        page_rating_votes: int = 0,
    ) -> LinkDataModel:
        """Helper to insert a minimal LinkDataModel entry."""
        entry = LinkDataModel(
            link=link,
            title="Test",
            date_published=date_published,
            date_created=date_created or datetime.now(timezone.utc),
            date_dead_since=date_dead_since,
            permanent=permanent,
            bookmarked=bookmarked,
            page_rating_votes=page_rating_votes,
        )
        self.session.add(entry)
        self.session.commit()
        return entry

    def test_cleanup_removes_old_links(self):
        """CleanupJobHandler removes entries older than days_to_remove_links."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.days_to_remove_stale_entries = 0
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=31)
        new_date = datetime.now(timezone.utc) - timedelta(days=1)

        old_entry = self._add_entry("https://old.example.com", date_published=old_date)
        new_entry = self._add_entry(
            "https://recent.example.com", date_published=new_date
        )

        job = self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        result = executor.process_one(session=self.session)

        self.assertTrue(result["success"])
        # Old entry should be gone, new entry should remain
        self.assertIsNone(self.entry_repo.get_by_id(old_entry.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(new_entry.id))

    def test_cleanup_removes_stale_dead_entries(self):
        """CleanupJobHandler removes entries dead longer than days_to_remove_stale_entries."""
        config = self.config_repo.get()
        config.days_to_remove_links = 0
        config.days_to_remove_stale_entries = 14
        self.session.commit()

        old_dead = datetime.now(timezone.utc) - timedelta(days=15)
        recent_dead = datetime.now(timezone.utc) - timedelta(days=1)

        dead_old = self._add_entry(
            "https://dead-old.example.com", date_dead_since=old_dead
        )
        dead_recent = self._add_entry(
            "https://dead-recent.example.com", date_dead_since=recent_dead
        )
        alive = self._add_entry("https://alive.example.com")

        job = self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNone(self.entry_repo.get_by_id(dead_old.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(dead_recent.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(alive.id))

    def test_cleanup_skips_removal_when_days_zero(self):
        """CleanupJobHandler does not remove entries when days_ fields are 0."""
        config = self.config_repo.get()
        config.days_to_remove_links = 0
        config.days_to_remove_stale_entries = 0
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=3650)
        old_dead = datetime.now(timezone.utc) - timedelta(days=3650)

        e1 = self._add_entry("https://very-old.example.com", date_published=old_date)
        e2 = self._add_entry(
            "https://very-old-dead.example.com", date_dead_since=old_dead
        )

        job = self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNotNone(self.entry_repo.get_by_id(e1.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(e2.id))

    def test_cleanup_preserves_permanent_entries_when_not_allowed(self):
        """CleanupJobHandler preserves permanent entries when allow_remove_permanent_entries is False."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_permanent_entries = False
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        perm_entry = self._add_entry(
            "https://permanent.example.com", date_published=old_date, permanent=True
        )
        regular_entry = self._add_entry(
            "https://regular.example.com", date_published=old_date, permanent=False
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        # Permanent should be preserved, regular should be removed
        self.assertIsNotNone(self.entry_repo.get_by_id(perm_entry.id))
        self.assertIsNone(self.entry_repo.get_by_id(regular_entry.id))

    def test_cleanup_removes_permanent_entries_when_allowed(self):
        """CleanupJobHandler removes permanent entries when allow_remove_permanent_entries is True."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_permanent_entries = True
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        perm_entry = self._add_entry(
            "https://permanent-allowed.example.com",
            date_published=old_date,
            permanent=True,
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNone(self.entry_repo.get_by_id(perm_entry.id))

    def test_cleanup_preserves_bookmarked_entries_when_not_allowed(self):
        """CleanupJobHandler preserves bookmarked entries when allow_remove_bookmarked_entries is False."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_bookmarked_entries = False
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        bm_entry = self._add_entry(
            "https://bookmarked.example.com", date_published=old_date, bookmarked=True
        )
        regular_entry = self._add_entry(
            "https://not-bookmarked.example.com",
            date_published=old_date,
            bookmarked=False,
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNotNone(self.entry_repo.get_by_id(bm_entry.id))
        self.assertIsNone(self.entry_repo.get_by_id(regular_entry.id))

    def test_cleanup_removes_bookmarked_entries_when_allowed(self):
        """CleanupJobHandler removes bookmarked entries when allow_remove_bookmarked_entries is True."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_bookmarked_entries = True
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        bm_entry = self._add_entry(
            "https://bookmarked-allowed.example.com",
            date_published=old_date,
            bookmarked=True,
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNone(self.entry_repo.get_by_id(bm_entry.id))

    def test_cleanup_preserves_voted_entries_when_not_allowed(self):
        """CleanupJobHandler preserves voted entries when allow_remove_votes_entries is False."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_votes_entries = False
        config.remove_entry_vote_threshold = 0
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        voted_entry = self._add_entry(
            "https://voted.example.com", date_published=old_date, page_rating_votes=5
        )
        unvoted_entry = self._add_entry(
            "https://unvoted.example.com", date_published=old_date, page_rating_votes=0
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNotNone(self.entry_repo.get_by_id(voted_entry.id))
        self.assertIsNone(self.entry_repo.get_by_id(unvoted_entry.id))

    def test_cleanup_removes_voted_entries_when_allowed(self):
        """CleanupJobHandler removes voted entries when allow_remove_votes_entries is True and threshold is 0."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_votes_entries = True
        config.remove_entry_vote_threshold = 0
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        voted_entry = self._add_entry(
            "https://voted-allowed.example.com",
            date_published=old_date,
            page_rating_votes=5,
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNone(self.entry_repo.get_by_id(voted_entry.id))

    def test_cleanup_respects_vote_threshold(self):
        """CleanupJobHandler only removes entries whose votes do not exceed remove_entry_vote_threshold."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        config.allow_remove_votes_entries = True
        config.remove_entry_vote_threshold = 5
        self.session.commit()

        old_date = datetime.now(timezone.utc) - timedelta(days=35)
        low_vote_entry = self._add_entry(
            "https://low-vote.example.com",
            date_published=old_date,
            page_rating_votes=3,
        )
        high_vote_entry = self._add_entry(
            "https://high-vote.example.com",
            date_published=old_date,
            page_rating_votes=10,
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        # Low vote (<= 5) should be removed, high vote (> 5) should be preserved
        self.assertIsNone(self.entry_repo.get_by_id(low_vote_entry.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(high_vote_entry.id))

    def test_cleanup_stale_dead_entries_respects_protection_switches(self):
        """CleanupJobHandler respects permanent, bookmark, and votes switches when removing stale dead entries."""
        config = self.config_repo.get()
        config.days_to_remove_links = 0
        config.days_to_remove_stale_entries = 14
        config.allow_remove_permanent_entries = False
        config.allow_remove_bookmarked_entries = False
        config.allow_remove_votes_entries = False
        config.remove_entry_vote_threshold = 0
        self.session.commit()

        old_dead = datetime.now(timezone.utc) - timedelta(days=20)
        dead_perm = self._add_entry(
            "https://dead-perm.example.com", date_dead_since=old_dead, permanent=True
        )
        dead_bm = self._add_entry(
            "https://dead-bm.example.com", date_dead_since=old_dead, bookmarked=True
        )
        dead_voted = self._add_entry(
            "https://dead-voted.example.com",
            date_dead_since=old_dead,
            page_rating_votes=4,
        )
        dead_regular = self._add_entry(
            "https://dead-reg.example.com", date_dead_since=old_dead
        )

        self.job_repo.enqueue_job(
            job="cleanup", subject="system", priority=1, enabled=True
        )
        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        executor.process_one(session=self.session)

        self.assertIsNotNone(self.entry_repo.get_by_id(dead_perm.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(dead_bm.id))
        self.assertIsNotNone(self.entry_repo.get_by_id(dead_voted.id))
        self.assertIsNone(self.entry_repo.get_by_id(dead_regular.id))

    def test_enqueue_cleanup_if_needed_enqueues_when_not_done_today(self):
        """enqueue_cleanup_if_needed enqueues cleanup job when retention is configured and none ran today."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_cleanup_if_needed(session=self.session)

        self.assertTrue(enqueued)
        jobs = self.job_repo.list_jobs(job_type="cleanup")
        self.assertEqual(len(jobs), 1)

    def test_enqueue_cleanup_if_needed_skips_when_done_today(self):
        """enqueue_cleanup_if_needed does not enqueue if cleanup history entry exists for today."""
        config = self.config_repo.get()
        config.days_to_remove_links = 30
        self.session.commit()

        today = datetime.now(timezone.utc)
        history = BackgroundJobHistory(
            job="cleanup",
            subject="system",
            date_created=today,
        )
        self.session.add(history)
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_cleanup_if_needed(session=self.session)

        self.assertFalse(enqueued)
        jobs = self.job_repo.list_jobs(job_type="cleanup")
        self.assertEqual(len(jobs), 0)

    def test_enqueue_cleanup_if_needed_skips_when_days_zero(self):
        """enqueue_cleanup_if_needed skips enqueuing if both retention days are 0."""
        config = self.config_repo.get()
        config.days_to_remove_links = 0
        config.days_to_remove_stale_entries = 0
        self.session.commit()

        executor = JobExecutor(session=self.session, auto_refresh_sources=False)
        enqueued = executor.enqueue_cleanup_if_needed(session=self.session)

        self.assertFalse(enqueued)
        jobs = self.job_repo.list_jobs(job_type="cleanup")
        self.assertEqual(len(jobs), 0)


if __name__ == "__main__":
    unittest.main()
