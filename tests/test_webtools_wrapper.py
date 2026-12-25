"""
Unit and integration tests for UrlWrapper and SourceService integration.
"""

from datetime import datetime, timezone
import hashlib
import unittest
from unittest.mock import MagicMock, patch
from sqlalchemy import select
from webtoolkit import BaseUrl, RemoteUrl
from webtoolkit.response import PageResponseObject
from linkarchivetools.model.definitions import (
    AppLogging,
    BackgroundJob,
    ConfigurationEntry,
    LinkDataModel,
    SourceOperationalData,
    SourcesTable,
)
from yafr.app import create_app
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from yafr.db import (
    BlockEntryRepository,
    LoggingRepository,
    RulesRepository,
    SourceRepository,
    close_session,
    get_session,
)
from linkarchivetools.services import SourceService
from linkarchivetools.services import UrlWrapper


class TestSourceServiceWithWrapper(unittest.TestCase):
    """
    Integration tests verifying SourceService uses UrlWrapper.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-source-service",
            }
        )
        self.session = get_session()
        self.source_repo = SourceRepository(self.session)
        self.rules_repo = RulesRepository(self.session)
        self.block_repo = BlockEntryRepository(self.session)
        self.log_repo = LoggingRepository(self.session)
        self.source = self.source_repo.add_source(
            url="https://example.com/feed.xml",
            title="Test Feed",
            source_type="RSS",
            enabled=True,
        )

    def tearDown(self):
        close_session()

    def test_fetch_source_success_creates_entries(self):
        """
        SourceService._execute_fetch downloads through UrlWrapper and creates LinkDataModel rows.
        """
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Test Feed</title>
            <link>https://example.com</link>
            <item>
              <title>Entry Number One</title>
              <link>https://example.com/entry-1</link>
              <description>First description</description>
            </item>
            <item>
              <title>Entry Number Two</title>
              <link>https://example.com/entry-2</link>
              <description>Second description</description>
            </item>
          </channel>
        </rss>"""

        mock_resp = PageResponseObject(
            url=self.source.url,
            status_code=200,
            text=sample_rss,
            binary=sample_rss.encode("utf-8"),
        )

        with patch.object(BaseUrl, "get_response", return_value=mock_resp):
            res = SourceService.fetch_source(self.source.id, session=self.session)
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("entries_added"), 2)

            # Verify in DB
            entries = (
                self.session.execute(
                    select(LinkDataModel).where(
                        LinkDataModel.source_id == self.source.id
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(entries), 2)
            links = [e.link for e in entries]
            self.assertIn("https://example.com/entry-1", links)
            self.assertIn("https://example.com/entry-2", links)

            # Verify operational data
            op_data = self.session.execute(
                select(SourceOperationalData).where(
                    SourceOperationalData.source_id == self.source.id
                )
            ).scalar_one()
            self.assertEqual(op_data.number_of_entries, 2)
            self.assertEqual(op_data.consecutive_errors, 0)
            self.assertIsNotNone(op_data.page_hash)

    def test_fetch_rss_source_with_regex_match_filter(self):
        """
        When source.xpath regex match pattern is specified on RSS source,
        only entries matching re.match(source.xpath, link) are ingested.
        """
        filtered_source = self.source_repo.add_source(
            url="https://filtered.example.com/feed.xml",
            title="Filtered RSS",
            source_type="RSS",
            xpath=r"https://filtered\.example\.com/allowed/.*",
            enabled=True,
        )
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Filtered RSS</title>
            <link>https://filtered.example.com</link>
            <item>
              <title>Allowed Entry</title>
              <link>https://filtered.example.com/allowed/item-1</link>
            </item>
            <item>
              <title>Ignored Entry</title>
              <link>https://filtered.example.com/ignored/item-2</link>
            </item>
          </channel>
        </rss>"""

        mock_resp = PageResponseObject(
            url=filtered_source.url,
            status_code=200,
            text=sample_rss,
            binary=sample_rss.encode("utf-8"),
        )

        with patch.object(BaseUrl, "get_response", return_value=mock_resp):
            res = SourceService.fetch_source(filtered_source.id, session=self.session)
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("entries_added"), 1)

            entries = (
                self.session.execute(
                    select(LinkDataModel).where(
                        LinkDataModel.source_id == filtered_source.id
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(entries), 1)
            self.assertEqual(
                entries[0].link, "https://filtered.example.com/allowed/item-1"
            )

    def test_fetch_parse_source_with_regex_match_filter(self):
        """
        When source.xpath regex match pattern is specified on PARSE source,
        only links matching re.match(source.xpath, link) are ingested.
        """
        parse_source = self.source_repo.add_source(
            url="https://parse.example.com/index.html",
            title="Parse Source Test",
            source_type="PARSE",
            xpath=r"https://parse\.example\.com/posts/\d+",
            enabled=True,
        )

        mock_resp = PageResponseObject(
            url=parse_source.url,
            status_code=200,
            text="<html><body>mock</body></html>",
            binary=b"<html><body>mock</body></html>",
        )

        discovered_links = [
            "https://parse.example.com/posts/101",
            "https://parse.example.com/posts/102",
            "https://parse.example.com/about",
            "https://other.com/external",
        ]

        with patch.object(
            BaseUrl, "get_response", return_value=mock_resp
        ), patch.object(BaseUrl, "get_content_links", return_value=discovered_links):
            res = SourceService.fetch_source(parse_source.id, session=self.session)
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("entries_added"), 2)

            entries = (
                self.session.execute(
                    select(LinkDataModel).where(
                        LinkDataModel.source_id == parse_source.id
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(entries), 2)
            links = {e.link for e in entries}
            self.assertEqual(
                links,
                {
                    "https://parse.example.com/posts/101",
                    "https://parse.example.com/posts/102",
                },
            )

            # Verify background link-update-data jobs were enqueued for each extracted link
            jobs = (
                self.session.execute(
                    select(BackgroundJob).where(BackgroundJob.job == "link-update-data")
                )
                .scalars()
                .all()
            )
            job_subjects = {j.subject for j in jobs}
            self.assertEqual(
                job_subjects,
                {
                    "https://parse.example.com/posts/101",
                    "https://parse.example.com/posts/102",
                },
            )

    def test_fetch_source_unchanged_hash_skips_parsing(self):
        """
        When hash matches previous fetch, SourceService returns status='unchanged'.
        """
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Unchanged Feed</title>
            <item>
              <title>Static Item</title>
              <link>https://example.com/static</link>
            </item>
          </channel>
        </rss>"""

        content_bytes = sample_rss.encode("utf-8")
        page_hash = hashlib.sha256(content_bytes).digest()

        # Update existing op_data with this page_hash
        op_data = (
            self.session.execute(
                select(SourceOperationalData).where(
                    SourceOperationalData.source_id == self.source.id
                )
            )
            .scalars()
            .first()
        )
        if op_data is None:
            op_data = SourceOperationalData(source_id=self.source.id)
            self.session.add(op_data)
        op_data.page_hash = page_hash
        op_data.body_hash = page_hash
        op_data.consecutive_errors = 0
        op_data.number_of_entries = 1
        self.session.commit()

        mock_resp = PageResponseObject(
            url=self.source.url,
            status_code=200,
            text=sample_rss,
            binary=content_bytes,
        )

        with patch.object(BaseUrl, "get_response", return_value=mock_resp):
            res = SourceService.fetch_source(self.source.id, session=self.session)
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("status"), "unchanged")
            self.assertEqual(res.get("entries_added"), 0)

    def test_fetch_source_network_error_tracks_consecutive_errors(self):
        """
        When UrlWrapper returns invalid response, consecutive_errors increments.
        """
        mock_resp = PageResponseObject(
            url=self.source.url,
            status_code=500,
            text=None,
        )
        mock_resp.add_error("Internal Server Error")

        with patch.object(BaseUrl, "get_response", return_value=mock_resp):
            res = SourceService.fetch_source(self.source.id, session=self.session)
            self.assertFalse(res.get("success"))
            self.assertTrue(res.get("consume"))
            self.assertEqual(res.get("status"), "error")

            op_data = self.session.execute(
                select(SourceOperationalData).where(
                    SourceOperationalData.source_id == self.source.id
                )
            ).scalar_one()
            self.assertEqual(op_data.consecutive_errors, 1)

    def test_fetch_email_source_success(self):
        """
        SourceService._execute_fetch_email extracts emails via EmailReader and creates LinkDataModel rows.
        """
        from linkarchivetools.model.definitions import Credentials, User

        user = self.session.execute(select(User).limit(1)).scalar_one_or_none()
        if not user:
            user = User(
                username="testuser",
                password="",
                first_name="",
                last_name="",
                email="",
                is_superuser=True,
                is_active=True,
                is_staff=True,
            )
            self.session.add(user)
            self.session.flush()

        creds = Credentials(
            name="Test Mail Creds",
            credential_type="email",
            username="reader@example.com",
            password="secretpassword",
            user_id=user.id,
        )
        self.session.add(creds)
        self.session.flush()

        email_source = self.source_repo.add_source(
            url="imap.example.com",
            title="Tech Newsletter",
            source_type="EMAIL",
            credentials_id=creds.id,
            enabled=True,
        )

        mock_email = MagicMock()
        mock_email.id = "msg123"
        mock_email.title = "Weekly Digest #42"
        mock_email.date_published = datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
        mock_email.body = "Here are the top stories of the week."
        mock_email.author = "Weekly Editor"

        with patch("linkarchivetools.services.sourceservice.EmailReader") as MockEmailReader:
            instance = MockEmailReader.return_value
            instance.connect.return_value = True
            instance.get_emails.return_value = [mock_email]

            res = SourceService.fetch_source(email_source.id, session=self.session)
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("entries_added"), 1)

            # Verify in DB
            entries = (
                self.session.execute(
                    select(LinkDataModel).where(
                        LinkDataModel.source_id == email_source.id
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].title, "Weekly Digest #42")
            self.assertEqual(
                entries[0].link, "email://imap.example.com/reader@example.com/msg123"
            )
            self.assertEqual(
                entries[0].description, "Here are the top stories of the week."
            )

            # Operational data: email sources do not store page_hash / body_hash
            op_data = self.session.execute(
                select(SourceOperationalData).where(
                    SourceOperationalData.source_id == email_source.id
                )
            ).scalar_one()
            self.assertEqual(op_data.number_of_entries, 1)
            self.assertIsNone(op_data.page_hash)
            self.assertIsNone(op_data.body_hash)
            self.assertEqual(op_data.consecutive_errors, 0)

    def test_fetch_source_removed_when_blocked_by_entry_rule(self):
        """When source.url matches an EntryRule with block=True, source is removed and applogging records it."""
        blocked_source = self.source_repo.add_source(
            url="https://spam-feed.example.com/rss",
            title="Spammy Feed",
            source_type="RSS",
            enabled=True,
        )
        source_id = blocked_source.id

        # Add EntryRule with block=True
        self.rules_repo.add_rule(
            rule_name="Block Spam Feed",
            trigger_rule_url=r".*spam-feed\.example\.com.*",
            block=True,
            priority=1,
            enabled=True,
        )

        res = SourceService.fetch_source(source_id, session=self.session)

        # Status is removed
        self.assertEqual(res.get("status"), "removed")
        self.assertTrue(res.get("success"))

        # Source is removed from database
        self.assertIsNone(self.source_repo.get_by_id(source_id))

        # AppLogging contains notification
        logs = self.log_repo.list_logs(limit=10)
        self.assertTrue(
            any("removed (blocked)" in (log.info_text or "") for log in logs)
        )
        self.assertTrue(
            any("Block Spam Feed" in (log.detail_text or "") for log in logs)
        )

    def test_fetch_source_removed_when_blocked_by_block_entry(self):
        """When source.url matches a BlockEntry pattern, source is removed and applogging records it."""
        blocked_source = self.source_repo.add_source(
            url="https://tracker-ads.net/syndication/rss",
            title="Tracker Feed",
            source_type="RSS",
            enabled=True,
        )
        source_id = blocked_source.id

        # Add BlockEntry whose url matches part of the source link
        self.block_repo.add_entry("tracker-ads.net")

        res = SourceService.fetch_source(source_id, session=self.session)

        # Status is removed
        self.assertEqual(res.get("status"), "removed")
        self.assertTrue(res.get("success"))

        # Source is removed from database
        self.assertIsNone(self.source_repo.get_by_id(source_id))

        # AppLogging contains notification
        logs = self.log_repo.list_logs(limit=10)
        self.assertTrue(
            any("removed (blocked)" in (log.info_text or "") for log in logs)
        )
        self.assertTrue(
            any("tracker-ads.net" in (log.detail_text or "") for log in logs)
        )

    def test_fetch_rss_updates_title_when_default_or_empty(self):
        """RSS fetch updates source.title when title matches source.url or is empty."""
        rss_source = self.source_repo.add_source(
            url="https://example.com/default-title-feed.xml",
            title="https://example.com/default-title-feed.xml",
            source_type="RSS",
            enabled=True,
        )
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Discovered RSS Title</title>
            <link>https://example.com</link>
            <item>
              <title>Item 1</title>
              <link>https://example.com/item-1</link>
            </item>
          </channel>
        </rss>"""

        mock_resp = PageResponseObject(
            url=rss_source.url,
            status_code=200,
            text=sample_rss,
            binary=sample_rss.encode("utf-8"),
        )

        with (
            patch.object(BaseUrl, "get_response", return_value=mock_resp),
            patch.object(BaseUrl, "get_title", return_value="Discovered RSS Title"),
        ):
            res = SourceService.fetch_source(rss_source.id, session=self.session)
            self.assertTrue(res.get("success"))

        refreshed = self.source_repo.get_by_id(rss_source.id)
        self.assertEqual(refreshed.title, "Discovered RSS Title")

    def test_fetch_rss_preserves_custom_title(self):
        """RSS fetch does not overwrite a user-customized source.title."""
        rss_source = self.source_repo.add_source(
            url="https://example.com/custom-title-feed.xml",
            title="My Custom Feed Name",
            source_type="RSS",
            enabled=True,
        )
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Upstream Feed Title</title>
            <link>https://example.com</link>
            <item>
              <title>Item 1</title>
              <link>https://example.com/item-2</link>
            </item>
          </channel>
        </rss>"""

        mock_resp = PageResponseObject(
            url=rss_source.url,
            status_code=200,
            text=sample_rss,
            binary=sample_rss.encode("utf-8"),
        )

        with (
            patch.object(BaseUrl, "get_response", return_value=mock_resp),
            patch.object(BaseUrl, "get_title", return_value="Discovered RSS Title"),
        ):
            res = SourceService.fetch_source(rss_source.id, session=self.session)
            self.assertTrue(res.get("success"))

        refreshed = self.source_repo.get_by_id(rss_source.id)
        self.assertEqual(refreshed.title, "My Custom Feed Name")

    def test_fetch_parse_updates_title_when_default(self):
        """PARSE fetch updates source.title when title matches source.url."""
        parse_source = self.source_repo.add_source(
            url="https://example.com/articles/",
            title="https://example.com/articles",
            source_type="PARSE",
            enabled=True,
        )
        sample_html = """<html><head><title>Articles Index</title></head>
        <body><a href="https://example.com/articles/post-1">Post 1</a></body></html>"""

        mock_resp = PageResponseObject(
            url=parse_source.url,
            status_code=200,
            text=sample_html,
            binary=sample_html.encode("utf-8"),
        )

        with (
            patch.object(BaseUrl, "get_response", return_value=mock_resp),
            patch.object(BaseUrl, "get_title", return_value="Articles Index"),
        ):
            res = SourceService.fetch_source(parse_source.id, session=self.session)
            self.assertTrue(res.get("success"))

        refreshed = self.source_repo.get_by_id(parse_source.id)
        self.assertEqual(refreshed.title, "Articles Index")


class TestWebToolsStatusApi(unittest.TestCase):
    """
    Test suite for WebTools reachability and API status endpoints.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-webtools-api",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.config_repo = ConfigurationEntryService(session=self.session)
        self.config = self.config_repo.get()
        self.config.remote_webtools_server_location = None
        self.session.commit()

    def tearDown(self):
        close_session()

    def test_api_webtools_status_endpoint(self):
        """
        GET /api/config/webtools-status returns current configured status.
        """
        self.config.remote_webtools_server_location = "http://192.168.0.200:3000"
        self.session.commit()

        mock_resp = MagicMock(status_code=200)
        with patch("requests.get", return_value=mock_resp):
            resp = self.client.get("/api/config/webtools-status")
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data.get("success"))
            self.assertTrue(data.get("configured"))
            self.assertTrue(data.get("online"))

    def test_api_test_webtools_endpoint(self):
        """
        POST /api/config/test-webtools tests reachability of submitted URL.
        """
        mock_resp = MagicMock(status_code=200)
        with patch("requests.get", return_value=mock_resp):
            resp = self.client.post(
                "/api/config/test-webtools",
                json={"url": "http://192.168.0.200:3000"},
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data.get("success"))
            self.assertTrue(data.get("online"))


if __name__ == "__main__":
    unittest.main()
