"""
Unit and integration tests for SourceBuilder and Validation Pipeline.
"""

import unittest

from sqlalchemy import select
from linkarchivetools.model.definitions import (
    BackgroundJob,
    Credentials,
    SourceOperationalData,
    SourcesTable,
)
from linkarchivetools.services import SourceService
from yafr.app import create_app
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from yafr.db import (
    BlockEntryRepository,
    RulesRepository,
    SourceRepository,
    close_session,
    get_session,
)
from linkarchivetools.builders import SourceBuilder


class TestSourceBuilder(unittest.TestCase):
    """
    Test suite for SourceBuilder sanitization, configuration policy validation,
    EntryRules and BlockEntry matching, persistence, and route integration.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-source-builder",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.config_repo = ConfigurationEntryService(session=self.session)
        self.source_repo = SourceRepository(self.session)
        self.rules_repo = RulesRepository(self.session)
        self.block_repo = BlockEntryRepository(self.session)
        self.config = self.config_repo.get()

    def tearDown(self):
        close_session()

    def test_sanitize_url_and_preferences(self):
        """Sanitizes trailing slashes and honors prefer_https_links / prefer_non_www_links."""
        self.config.prefer_https_links = True
        self.config.prefer_non_www_links = True
        self.session.commit()

        builder = SourceBuilder(session=self.session, config=self.config)
        self.assertEqual(
            builder.sanitize_url("  http://www.example.com/feed.xml/  "),
            "https://example.com/feed.xml",
        )
        self.assertEqual(builder.sanitize_url(""), "")

    def test_can_build_empty_and_policy_flags(self):
        """Enforces ConfigurationEntry accept_* flags and ignore_policy override."""
        self.config.accept_ip_links = False
        self.config.accept_onion_links = False
        self.session.commit()

        builder = SourceBuilder(session=self.session, config=self.config)

        ok_empty, reason_empty = builder.can_build("")
        self.assertFalse(ok_empty)
        self.assertIn("empty", reason_empty.lower())

        ok_ip, reason_ip = builder.can_build("http://127.0.0.1/rss")
        self.assertFalse(ok_ip)
        self.assertIn("IP address", reason_ip)

        ok_onion, reason_onion = builder.can_build(
            "http://expyuz5wqqfdgah56trldsd.onion/rss"
        )
        self.assertFalse(ok_onion)
        self.assertIn("Onion", reason_onion)

        ok_override, _ = builder.can_build("http://127.0.0.1/rss", ignore_policy=True)
        self.assertTrue(ok_override)

    def test_can_build_email_source_allows_imaps_scheme(self):
        """EMAIL sources allow imaps:// URLs without failing web-link scheme checks."""
        builder = SourceBuilder(session=self.session, config=self.config)
        ok, reason = builder.can_build(
            "imaps://imap.example.com:993", source_type=SourceService.SOURCE_TYPE_EMAIL
        )
        self.assertTrue(ok, msg=reason)

    def test_rules_matching_blocks_source(self):
        """EntryRules with block=True reject matching candidate sources."""
        self.rules_repo.add_rule(
            rule_name="Block Spam Feeds",
            trigger_rule_url=r".*spam-feed\.com.*",
            block=True,
            priority=1,
            enabled=True,
        )

        builder = SourceBuilder(session=self.session)
        allowed, reason = builder.can_build("https://spam-feed.com/rss.xml")
        self.assertFalse(allowed)
        self.assertIn("blocked by entry rule", reason)

        self.assertIsNone(builder.build_and_save("https://spam-feed.com/rss.xml"))

    def test_block_entry_blocks_source(self):
        """BlockEntry patterns reject matching candidate sources."""
        self.block_repo.add_entry(url="blocked-domain.org")

        builder = SourceBuilder(session=self.session)
        allowed, reason = builder.can_build("https://news.blocked-domain.org/feed")
        self.assertFalse(allowed)
        self.assertIn("blocked by block entry", reason)
        self.assertIsNone(
            builder.build_and_save("https://news.blocked-domain.org/feed")
        )

    def test_rules_apply_auto_tag_and_age_limit_to_source(self):
        """Matching EntryRules propagate auto_tag and apply_age_limit to built SourcesTable."""
        self.rules_repo.add_rule(
            rule_name="Mature Feed Rule",
            trigger_rule_url=r".*mature-news\.example\.com.*",
            auto_tag="news, mature",
            apply_age_limit=18,
            priority=1,
            enabled=True,
        )

        builder = SourceBuilder(session=self.session)
        source = builder.build_and_save(
            url="https://mature-news.example.com/rss",
            title="Mature News",
            auto_tag="rss, news",
            age=12,
        )
        self.assertIsNotNone(source)
        self.assertEqual(source.age, 18)
        self.assertEqual(source.auto_tag, "rss, news, mature")

    def test_duplicate_detection_and_operational_data_creation(self):
        """Creates SourceOperationalData, optional fetch job, and blocks duplicates."""
        created = SourceBuilder.create(
            url="https://valid.example.com/feed.xml/",
            title="Valid Feed",
            session=self.session,
            enqueue_fetch_job=True,
        )
        self.assertIsNotNone(created)
        self.assertEqual(created.url, "https://valid.example.com/feed.xml")

        op_data = self.session.execute(
            select(SourceOperationalData).where(
                SourceOperationalData.source_id == created.id
            )
        ).scalar_one_or_none()
        self.assertIsNotNone(op_data)
        self.assertEqual(op_data.consecutive_errors, 0)

        job = self.session.execute(
            select(BackgroundJob).where(
                BackgroundJob.job == "process-source",
                BackgroundJob.subject == str(created.id),
            )
        ).scalar_one_or_none()
        self.assertIsNotNone(job)

        builder = SourceBuilder(session=self.session)
        self.assertTrue(builder.is_duplicate("https://valid.example.com/feed.xml"))
        dup_res = builder.build_and_save("https://valid.example.com/feed.xml")
        self.assertIsNone(dup_res)
        self.assertIn("Duplicate source", builder.last_rejection_reason)

    def test_routes_and_batch_api_enforce_source_builder(self):
        """Web routes and batch-add API reject sources blocked by EntryRules or BlockEntry."""
        self.rules_repo.add_rule(
            rule_name="Block Evil",
            trigger_rule_url=r".*evil\.example\.com.*",
            block=True,
            priority=1,
            enabled=True,
        )
        self.block_repo.add_entry(url="banned.example.org")

        # RSS route blocked by EntryRules
        res_rss = self.client.post(
            "/sources/new/rss",
            data={"url": "https://evil.example.com/rss", "title": "Evil"},
            follow_redirects=True,
        )
        self.assertEqual(res_rss.status_code, 200)
        self.assertIn("blocked by entry rule", res_rss.get_data(as_text=True))
        self.assertIsNone(self.source_repo.get_by_url("https://evil.example.com/rss"))

        # Email route blocked by BlockEntry without leaving orphan Credentials
        res_email = self.client.post(
            "/sources/new/email",
            data={
                "url": "imaps://mail.banned.example.org:993",
                "username": "u@banned.example.org",
                "password": "secret",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_email.status_code, 200)
        self.assertIn("blocked by block entry", res_email.get_data(as_text=True))
        self.assertEqual(
            self.session.execute(select(Credentials)).scalars().all(),
            [],
        )

        # Parse route blocked by BlockEntry
        res_parse = self.client.post(
            "/sources/new/parse",
            data={"url": "https://banned.example.org/links"},
            follow_redirects=True,
        )
        self.assertEqual(res_parse.status_code, 200)
        self.assertIn("blocked by block entry", res_parse.get_data(as_text=True))

        # Batch API rejects blocked URLs and accepts clean URL
        res_batch = self.client.post(
            "/api/sources/batch-add",
            json={
                "sources": [
                    {"url": "https://evil.example.com/feed", "source_type": "RSS"},
                    {"url": "https://banned.example.org/feed", "source_type": "RSS"},
                    {"url": "https://clean.example.com/feed", "source_type": "RSS"},
                ]
            },
        )
        self.assertEqual(res_batch.status_code, 200)
        data = res_batch.get_json()
        self.assertEqual(data["added_count"], 1)
        self.assertEqual(data["invalid_count"], 2)
        self.assertIsNotNone(
            self.source_repo.get_by_url("https://clean.example.com/feed")
        )
