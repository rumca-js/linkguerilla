"""
Integration tests for Sources views and REST API endpoints.
"""

from datetime import datetime, timedelta, timezone
import json
import time
import unittest
from unittest.mock import patch
from sqlalchemy import select
from linkarchivetools.model.definitions import (
    Credentials,
    LinkDataModel,
    SourceOperationalData,
    SourcesTable,
)
from yafr.app import create_app
from yafr.db import (
    SourceRepository,
    close_session,
    get_session,
)


class TestSourceRoutes(unittest.TestCase):
    """
    Test suite for SourcesListView, SourceDetailScreen, and SourceEdit screens.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-sources",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()

        self.repo = SourceRepository(self.session)

        # Seed sample sources
        self.s1 = self.repo.add_source(
            url="https://news.ycombinator.com/rss",
            title="Hacker News",
            source_type="RSS",
            enabled=True,
            auto_tag="tech, startups",
            fetch_period=1800,
        )

        self.s2 = self.repo.add_source(
            url="https://lwn.net/headlines/rss",
            title="Linux Weekly News",
            source_type="RSS",
            enabled=False,
            auto_tag="linux, kernel",
        )

        # Seed operational tracking data
        self.repo.update_operational_data(
            self.s1.id,
            consecutive_errors=0,
            number_of_entries=15,
            page_hash=b"fake_hash_1",
            body_hash=b"fake_hash_1",
            date_fetched=datetime.now(timezone.utc) - timedelta(minutes=10),
            date_successful_fetch=datetime.now(timezone.utc) - timedelta(minutes=10),
        )

        self.repo.update_operational_data(
            self.s2.id,
            consecutive_errors=2,
            number_of_entries=5,
            page_hash=b"fake_hash_2",
            body_hash=b"fake_hash_2",
            date_fetched=datetime.now(timezone.utc) - timedelta(hours=2),
        )

    def tearDown(self):
        close_session()

    def test_sources_list_empty_query(self):
        """GET /sources without query renders compact search bar and displays all sources."""
        response = self.client.get("/sources")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("top-source-search-input", html)
        self.assertIn("Search sources", html)
        self.assertIn("Add Source", html)
        self.assertIn("Hacker News", html)
        self.assertIn("Linux Weekly News", html)
        self.assertNotIn("main-source-search-input", html)
        self.assertNotIn("Browse All Sources", html)

    def test_sources_list_search_no_input_returns_all_data(self):
        """GET /sources?q= (source search with no input) returns all sources."""
        response = self.client.get("/sources?q=")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Hacker News", html)
        self.assertIn("Linux Weekly News", html)
        self.assertIn("Showing all", html)

    def test_sources_list_show_all(self):
        """GET /sources?all=1 renders list of all sources."""
        response = self.client.get("/sources?all=1")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Hacker News", html)
        self.assertIn("Linux Weekly News", html)
        self.assertIn("source-select-check", html)

    def test_sources_list_with_query(self):
        """GET /sources?q=Linux executes search and returns matching source."""
        response = self.client.get("/sources?q=Linux")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Linux Weekly News", html)
        self.assertNotIn("Hacker News", html)

    def test_sources_list_with_operator_and_filter(self):
        """GET /sources?q=title=Hacker&filter=title works properly."""
        response = self.client.get("/sources?q=title=Hacker&filter=title")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Hacker News", html)
        self.assertNotIn("Linux Weekly News", html)

    def test_sources_list_exact_operator(self):
        """GET /sources?q=title==Hacker News exact match."""
        response = self.client.get('/sources?q=title=="Hacker News"')
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Hacker News", html)

    def test_source_detail_screen(self):
        """GET /sources/<id> renders SourceDetailScreen with entries linking to /entries/<id>."""
        from linkarchivetools.model.definitions import LinkDataModel

        entry = LinkDataModel(
            link="https://news.ycombinator.com/item?id=123",
            title="Sample HN Item",
            source_id=self.s1.id,
            page_rating_votes=42,
        )
        self.session.add(entry)
        self.session.commit()

        response = self.client.get(f"/sources/{self.s1.id}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Hacker News", html)
        self.assertIn("https://news.ycombinator.com/rss", html)
        self.assertIn("Operational Hashes", html)
        self.assertIn("Stored Entries", html)
        self.assertIn("Fetch Period", html)
        self.assertIn("1,800s", html)
        self.assertIn(f"/entries/{entry.id}", html)
        self.assertIn("Sample HN Item", html)
        self.assertIn("Search in Entries", html)
        self.assertIn("link%3Dhttps", html)

        # Also test source without custom fetch_period displays Default
        res_s2 = self.client.get(f"/sources/{self.s2.id}")
        self.assertEqual(res_s2.status_code, 200)
        html_s2 = res_s2.get_data(as_text=True)
        self.assertIn("Fetch Period", html_s2)
        self.assertIn("Default", html_s2)

    def test_source_detail_404(self):
        """GET /sources/99999 returns 404 for non-existent source."""
        response = self.client.get("/sources/99999")
        self.assertEqual(response.status_code, 404)

    def test_source_detail_convert_ui_rss_source(self):
        """GET /sources/<id> for RSS source provides conversion to Parse, but not to RSS."""
        response = self.client.get(f"/sources/{self.s1.id}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("convertSourceDropdown", html)
        self.assertIn("btn-convert-to-parse", html)
        self.assertIn("Convert to Parse", html)
        self.assertNotIn("btn-convert-to-rss", html)

    def test_source_detail_convert_ui_parse_source(self):
        """GET /sources/<id> for Parse source provides conversion to RSS, but not to Parse."""
        parse_src = self.repo.add_source(
            url="https://example.com/parse-ui",
            title="Parse UI Source",
            source_type="PARSE",
        )
        response = self.client.get(f"/sources/{parse_src.id}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("convertSourceDropdown", html)
        self.assertIn("btn-convert-to-rss", html)
        self.assertIn("Convert to RSS", html)
        self.assertNotIn("btn-convert-to-parse", html)

    def test_source_detail_convert_ui_unfilled_source(self):
        """GET /sources/<id> for unfilled source provides conversion to BOTH Parse and RSS."""
        unfilled_src = self.repo.add_source(
            url="https://example.com/unfilled-ui",
            title="Unfilled UI Source",
            source_type="",
        )
        response = self.client.get(f"/sources/{unfilled_src.id}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("convertSourceDropdown", html)
        self.assertIn("btn-convert-to-rss", html)
        self.assertIn("btn-convert-to-parse", html)
        self.assertIn("Convert to RSS", html)
        self.assertIn("Convert to Parse", html)

    def test_source_detail_convert_ui_email_source(self):
        """GET /sources/<id> for EMAIL source does NOT provide conversion."""
        email_src = self.repo.add_source(
            url="imaps://imap.example.com",
            title="Email UI Source",
            source_type="EMAIL",
        )
        response = self.client.get(f"/sources/{email_src.id}")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("convertSourceDropdown", html)
        self.assertNotIn("btn-convert-to-rss", html)
        self.assertNotIn("btn-convert-to-parse", html)

    def test_source_detail_convert_html_form_post(self):
        """POST /sources/<id>/convert updates source_type and redirects."""
        res = self.client.post(
            f"/sources/{self.s1.id}/convert",
            data={"target_type": "PARSE"},
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        updated = self.repo.get_by_id(self.s1.id)
        self.assertEqual(updated.source_type, "PARSE")
        html = res.get_data(as_text=True)
        self.assertIn("Source converted to PARSE successfully.", html)

    def test_add_rss_source(self):
        """GET and POST /sources/new/rss creates new RSS source with optional regex match pattern."""
        # Test GET
        res_get = self.client.get("/sources/new/rss")
        self.assertEqual(res_get.status_code, 200)
        self.assertIn("Add New RSS", res_get.get_data(as_text=True))
        self.assertIn("fetch_period", res_get.get_data(as_text=True))
        self.assertIn("re.match", res_get.get_data(as_text=True))
        self.assertIn('id="auto_add_to_read_later"', res_get.get_data(as_text=True))

        # Test POST
        res_post = self.client.post(
            "/sources/new/rss",
            data={
                "title": "Ars Technica",
                "url": "https://feeds.arstechnica.com/arstechnica/index",
                "xpath": r"https://arstechnica\.com/.*",
                "enabled": "on",
                "auto_add_to_read_later": "on",
                "auto_tag": "tech, hardware",
                "language": "en",
                "age": "18",
                "fetch_period": "7200",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_post.status_code, 200)
        html = res_post.get_data(as_text=True)
        self.assertIn("Ars Technica", html)
        self.assertIn("7,200s", html)
        self.assertIn("badge-source-language", html)
        self.assertIn("badge-source-age", html)
        self.assertIn("badge-source-read-later", html)
        self.assertIn("Auto Read Later", html)
        self.assertIn("Age 18+", html)
        self.assertIn(r"https://arstechnica\.com/.*", html)

        # Verify in DB
        created = self.repo.get_by_url(
            "https://feeds.arstechnica.com/arstechnica/index"
        )
        self.assertIsNotNone(created)
        self.assertEqual(created.title, "Ars Technica")
        self.assertEqual(created.source_type, "RSS")
        self.assertTrue(created.auto_add_to_read_later)
        self.assertEqual(created.xpath, r"https://arstechnica\.com/.*")
        self.assertEqual(created.fetch_period, 7200)
        self.assertEqual(created.language, "en")
        self.assertEqual(created.age, 18)

    def test_edit_rss_source(self):
        """GET and POST /sources/<id>/edit-rss updates existing RSS source."""
        # Enable auto_add_to_read_later
        res_post = self.client.post(
            f"/sources/{self.s1.id}/edit-rss",
            data={
                "title": "Hacker News Frontpage",
                "url": "https://news.ycombinator.com/rss",
                "xpath": r"https://news\.ycombinator\.com/item\?id=\d+",
                "enabled": "on",
                "auto_add_to_read_later": "on",
                "auto_tag": "tech, yc",
                "language": "en",
                "age": "16",
                "fetch_period": "3600",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_post.status_code, 200)
        updated = self.repo.get_by_id(self.s1.id)
        self.assertEqual(updated.title, "Hacker News Frontpage")
        self.assertEqual(updated.xpath, r"https://news\.ycombinator\.com/item\?id=\d+")
        self.assertTrue(updated.auto_add_to_read_later)
        self.assertEqual(updated.auto_tag, "tech, yc")
        self.assertEqual(updated.language, "en")
        self.assertEqual(updated.age, 16)
        self.assertEqual(updated.fetch_period, 3600)

        # Verify GET edit page shows checkbox checked
        res_get = self.client.get(f"/sources/{self.s1.id}/edit-rss")
        self.assertEqual(res_get.status_code, 200)
        self.assertIn(
            'name="auto_add_to_read_later" \n            checked',
            res_get.get_data(as_text=True),
        )

        # Disable auto_add_to_read_later
        res_post_disable = self.client.post(
            f"/sources/{self.s1.id}/edit-rss",
            data={
                "title": "Hacker News Frontpage",
                "url": "https://news.ycombinator.com/rss",
                "enabled": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_post_disable.status_code, 200)
        self.session.refresh(updated)
        self.assertFalse(updated.auto_add_to_read_later)

    def test_add_and_edit_email_source(self):
        """GET and POST /sources/new/email creates email source and credentials."""
        # Test GET
        res_get = self.client.get("/sources/new/email")
        self.assertEqual(res_get.status_code, 200)
        self.assertIn('id="auto_add_to_read_later"', res_get.get_data(as_text=True))

        res_post = self.client.post(
            "/sources/new/email",
            data={
                "title": "Daily Newsletter",
                "url": "imaps://imap.example.com:993",
                "username": "reader@example.com",
                "password": "secretpassword",
                "enabled": "on",
                "auto_add_to_read_later": "on",
                "fetch_period": "1800",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_post.status_code, 200)

        # Verify source and credentials created
        created = self.repo.get_by_url("imaps://imap.example.com:993")
        self.assertIsNotNone(created)
        self.assertEqual(created.source_type, "EMAIL")
        self.assertTrue(created.auto_add_to_read_later)
        self.assertEqual(created.fetch_period, 1800)
        self.assertIsNotNone(created.credentials_id)

        cred = self.session.get(Credentials, created.credentials_id)
        self.assertIsNotNone(cred)
        self.assertEqual(cred.username, "reader@example.com")
        self.assertEqual(cred.password, "secretpassword")

        # Edit email source (turn off auto_add_to_read_later)
        res_edit = self.client.post(
            f"/sources/{created.id}/edit-email",
            data={
                "title": "Updated Newsletter",
                "url": "imaps://imap.example.com:993",
                "username": "newreader@example.com",
                "password": "newpassword",
                "enabled": "on",
                "fetch_period": "900",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_edit.status_code, 200)
        self.session.refresh(cred)
        self.session.refresh(created)
        self.assertEqual(cred.username, "newreader@example.com")
        self.assertEqual(cred.password, "newpassword")
        self.assertFalse(created.auto_add_to_read_later)
        self.assertEqual(created.fetch_period, 900)

    def test_add_and_edit_parse_source(self):
        """GET and POST /sources/new/parse creates custom parse source with re.match pattern."""
        res_get = self.client.get("/sources/new/parse")
        self.assertEqual(res_get.status_code, 200)
        self.assertIn("re.match", res_get.get_data(as_text=True))
        self.assertIn('id="auto_add_to_read_later"', res_get.get_data(as_text=True))

        res_post = self.client.post(
            "/sources/new/parse",
            data={
                "title": "Lobsters Scraping",
                "url": "https://lobste.rs",
                "xpath": r"https://lobste\.rs/s/.*",
                "enabled": "on",
                "auto_add_to_read_later": "on",
                "fetch_period": "86400",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_post.status_code, 200)

        created = self.repo.get_by_url("https://lobste.rs")
        self.assertIsNotNone(created)
        self.assertEqual(created.source_type, "PARSE")
        self.assertEqual(created.xpath, r"https://lobste\.rs/s/.*")
        self.assertTrue(created.auto_add_to_read_later)
        self.assertEqual(created.fetch_period, 86400)

        # Edit parse source (disable auto_add_to_read_later)
        res_edit = self.client.post(
            f"/sources/{created.id}/edit-parse",
            data={
                "title": "Lobsters Scraping Updated",
                "url": "https://lobste.rs",
                "xpath": r"https://lobste\.rs/s/\w+",
                "enabled": "on",
                "fetch_period": "43200",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_edit.status_code, 200)
        self.session.refresh(created)
        self.assertEqual(created.xpath, r"https://lobste\.rs/s/\w+")
        self.assertFalse(created.auto_add_to_read_later)
        self.assertEqual(created.fetch_period, 43200)


class TestSourceApi(unittest.TestCase):
    """
    Test suite for Source REST API endpoints (/api/sources).
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-sources-api",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.repo = SourceRepository(self.session)

        self.s1 = self.repo.add_source(
            url="https://example.com/feed1",
            title="Source One",
            enabled=True,
        )
        self.s2 = self.repo.add_source(
            url="https://example.com/feed2",
            title="Source Two",
            enabled=False,
        )

    def tearDown(self):
        close_session()

    def test_enable_disable_source(self):
        """POST /api/sources/<id>/disable and /enable toggles state."""
        # Disable s1
        res_dis = self.client.post(f"/api/sources/{self.s1.id}/disable")
        self.assertEqual(res_dis.status_code, 200)
        data = res_dis.get_json()
        self.assertTrue(data["success"])
        self.assertFalse(data["enabled"])

        s1_after_disable = SourceRepository(get_session()).get_by_id(self.s1.id)
        self.assertFalse(s1_after_disable.enabled)

        # Enable s1
        res_en = self.client.post(f"/api/sources/{self.s1.id}/enable")
        self.assertEqual(res_en.status_code, 200)
        data = res_en.get_json()
        self.assertTrue(data["success"])
        self.assertTrue(data["enabled"])

        s1_after_enable = SourceRepository(get_session()).get_by_id(self.s1.id)
        self.assertTrue(s1_after_enable.enabled)

    def test_delete_source(self):
        """DELETE /api/sources/<id> removes source and operational data."""
        source_id = self.s1.id
        res = self.client.delete(f"/api/sources/{source_id}")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["deleted_source_id"], source_id)

        # Verify removed from DB
        self.assertIsNone(self.repo.get_by_id(source_id))

    def test_batch_delete_sources(self):
        """POST /api/sources/batch-delete removes multiple sources."""
        s3 = self.repo.add_source(url="https://example.com/feed3", title="Source Three")
        ids = [self.s1.id, self.s2.id, s3.id]

        res = self.client.post(
            "/api/sources/batch-delete",
            json={"source_ids": ids},
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["deleted_count"], 3)

        for sid in ids:
            self.assertIsNone(self.repo.get_by_id(sid))

    def test_refresh_status(self):
        """GET /api/sources/refresh-status returns progress snapshot."""
        res = self.client.get("/api/sources/refresh-status")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("is_running", data)
        self.assertIn("percentage", data)
        self.assertIn("completed_sources", data)
        self.assertIn("total_sources", data)

    def test_fetch_all_endpoint(self):
        """POST /api/sources/fetch-all triggers batch refresh by enqueuing background jobs."""
        res = self.client.post(
            "/api/sources/fetch-all",
            json={"include_errors": True},
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertIn("queued_sources_count", data)
        self.assertEqual(data["queued_sources_count"], 1)

        # Verify process-source background job was enqueued in DB
        from yafr.db.job_repository import JobRepository

        job_repo = JobRepository(get_session())
        jobs = job_repo.list_jobs(job_type="process-source")
        self.assertTrue(any(j.subject == str(self.s1.id) for j in jobs))

    def test_fetch_source_endpoint_clears_hashes_and_enqueues_job(self):
        """POST /api/sources/<id>/fetch clears hashes and enqueues process-source job."""
        source_id = self.s1.id
        # Pre-set hashes
        self.repo.update_operational_data(
            source_id,
            page_hash=b"pre-existing-page-hash",
            body_hash=b"pre-existing-body-hash",
        )
        op_data = self.repo.get_operational_data(source_id)
        self.assertIsNotNone(op_data.page_hash)
        self.assertIsNotNone(op_data.body_hash)

        res = self.client.post(f"/api/sources/{source_id}/fetch")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["status"], "queued")
        self.assertIn("job_id", data)

        # Verify operational hashes were cleared
        op_data_after = self.repo.get_operational_data(source_id)
        self.assertIsNone(op_data_after.page_hash)
        self.assertIsNone(op_data_after.body_hash)

    def test_convert_source_rss_to_parse(self):
        """POST /api/sources/<id>/convert converts RSS source to PARSE."""
        self.assertEqual(self.s1.source_type.upper(), "RSS")
        res = self.client.post(
            f"/api/sources/{self.s1.id}/convert",
            json={"target_type": "PARSE"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source_type"], "PARSE")

        self.session.expire_all()
        updated = self.repo.get_by_id(self.s1.id)
        self.assertEqual(updated.source_type, "PARSE")

    def test_convert_source_parse_to_rss(self):
        """POST /api/sources/<id>/convert converts PARSE source to RSS."""
        parse_src = self.repo.add_source(
            url="https://example.com/parse-feed",
            title="Parse Source",
            source_type="PARSE",
        )
        res = self.client.post(
            f"/api/sources/{parse_src.id}/convert",
            json={"target_type": "RSS"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source_type"], "RSS")

        self.session.expire_all()
        updated = self.repo.get_by_id(parse_src.id)
        self.assertEqual(updated.source_type, "RSS")

    def test_convert_source_unfilled_to_rss_and_parse(self):
        """POST /api/sources/<id>/convert converts unfilled/empty source to RSS or PARSE."""
        unfilled_src1 = self.repo.add_source(
            url="https://example.com/unfilled1",
            title="Unfilled Source 1",
            source_type="",
        )
        res1 = self.client.post(
            f"/api/sources/{unfilled_src1.id}/convert",
            json={"target_type": "PARSE"},
        )
        self.assertEqual(res1.status_code, 200)
        self.session.expire_all()
        updated1 = self.repo.get_by_id(unfilled_src1.id)
        self.assertEqual(updated1.source_type, "PARSE")

        unfilled_src2 = self.repo.add_source(
            url="https://example.com/unfilled2",
            title="Unfilled Source 2",
            source_type=None,
        )
        res2 = self.client.post(
            f"/api/sources/{unfilled_src2.id}/convert",
            json={"target_type": "RSS"},
        )
        self.assertEqual(res2.status_code, 200)
        self.session.expire_all()
        updated2 = self.repo.get_by_id(unfilled_src2.id)
        self.assertEqual(updated2.source_type, "RSS")

    def test_convert_source_email_rejected(self):
        """POST /api/sources/<id>/convert rejects conversion for EMAIL sources."""
        email_src = self.repo.add_source(
            url="imaps://imap.mail.com",
            title="Email Source",
            source_type="EMAIL",
        )
        res = self.client.post(
            f"/api/sources/{email_src.id}/convert",
            json={"target_type": "PARSE"},
        )
        self.assertEqual(res.status_code, 400)
        data = res.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Email sources cannot be converted", data["error"])

    def test_convert_source_invalid_or_same_type(self):
        """POST /api/sources/<id>/convert rejects same type or invalid targets."""
        # Same type
        res_same = self.client.post(
            f"/api/sources/{self.s1.id}/convert",
            json={"target_type": "RSS"},
        )
        self.assertEqual(res_same.status_code, 400)
        self.assertIn("already of type RSS", res_same.get_json()["error"])

        # Invalid target (EMAIL)
        res_email = self.client.post(
            f"/api/sources/{self.s1.id}/convert",
            json={"target_type": "EMAIL"},
        )
        self.assertEqual(res_email.status_code, 400)
        self.assertIn("Allowed types: RSS, PARSE", res_email.get_json()["error"])

        # Non-existent source
        res_404 = self.client.post(
            "/api/sources/99999/convert",
            json={"target_type": "PARSE"},
        )
        self.assertEqual(res_404.status_code, 404)

    def test_source_thumbnails_case_insensitive(self):
        """Verify parse source thumbnail uses parse icon (bi-code-slash) in list and detail regardless of casing."""
        parse_lower = self.repo.add_source(
            url="https://example.com/parse-lower",
            title="Parse Lowercase Source",
            source_type="parse",
        )
        parse_upper = self.repo.add_source(
            url="https://example.com/parse-upper",
            title="Parse Uppercase Source",
            source_type="PARSE",
        )

        # Test detail page for lowercase parse source
        res_detail_lower = self.client.get(f"/sources/{parse_lower.id}")
        self.assertEqual(res_detail_lower.status_code, 200)
        html_detail_lower = res_detail_lower.get_data(as_text=True)
        self.assertIn("bi-code-slash fs-2 text-success", html_detail_lower)
        self.assertNotIn("bi-rss fs-2 text-warning", html_detail_lower)
        self.assertIn(f"/sources/{parse_lower.id}/edit-parse", html_detail_lower)

        # Test detail page for uppercase parse source
        res_detail_upper = self.client.get(f"/sources/{parse_upper.id}")
        self.assertEqual(res_detail_upper.status_code, 200)
        html_detail_upper = res_detail_upper.get_data(as_text=True)
        self.assertIn("bi-code-slash fs-2 text-success", html_detail_upper)
        self.assertNotIn("bi-rss fs-2 text-warning", html_detail_upper)
        self.assertIn(f"/sources/{parse_upper.id}/edit-parse", html_detail_upper)

        # Test list page
        res_list = self.client.get("/sources")
        self.assertEqual(res_list.status_code, 200)
        html_list = res_list.get_data(as_text=True)
        self.assertIn(f"/sources/{parse_lower.id}/edit-parse", html_list)
        self.assertIn(f"/sources/{parse_upper.id}/edit-parse", html_list)
        self.assertIn("bi-code-slash fs-5 text-success", html_list)


class TestSourceServiceTypeFixing(unittest.TestCase):
    """
    Unit and integration tests for source_type normalization and fixing in SourceService.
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
        self.repo = SourceRepository(self.session)

    def tearDown(self):
        close_session()

    def test_normalize_source_type_values(self):
        """Test normalize_source_type method normalizes various inputs to canonical types."""
        from linkarchivetools.services import SourceService
        from linkarchivetools.services import SourceService

        self.assertEqual(
            SourceService.normalize_source_type(None), SourceService.SOURCE_TYPE_RSS
        )
        self.assertEqual(
            SourceService.normalize_source_type(""), SourceService.SOURCE_TYPE_RSS
        )
        self.assertEqual(
            SourceService.normalize_source_type("   "), SourceService.SOURCE_TYPE_RSS
        )
        self.assertEqual(
            SourceService.normalize_source_type("email"), SourceService.SOURCE_TYPE_EMAIL
        )
        self.assertEqual(
            SourceService.normalize_source_type("Email"), SourceService.SOURCE_TYPE_EMAIL
        )
        self.assertEqual(
            SourceService.normalize_source_type("EMAIL"), SourceService.SOURCE_TYPE_EMAIL
        )
        self.assertEqual(
            SourceService.normalize_source_type("  email  "), SourceService.SOURCE_TYPE_EMAIL
        )
        self.assertEqual(
            SourceService.normalize_source_type("parse"), SourceService.SOURCE_TYPE_PARSE
        )
        self.assertEqual(
            SourceService.normalize_source_type("Parse"), SourceService.SOURCE_TYPE_PARSE
        )
        self.assertEqual(
            SourceService.normalize_source_type("PARSE"), SourceService.SOURCE_TYPE_PARSE
        )
        self.assertEqual(
            SourceService.normalize_source_type("rss"), SourceService.SOURCE_TYPE_RSS
        )
        self.assertEqual(
            SourceService.normalize_source_type("RSS"), SourceService.SOURCE_TYPE_RSS
        )
        self.assertEqual(
            SourceService.normalize_source_type("invalid_type"), SourceService.SOURCE_TYPE_RSS
        )

    def test_fix_source_type_on_model_and_db(self):
        """Test fix_source_type updates source.source_type on the model instance and persists."""
        from linkarchivetools.services import SourceService
        from linkarchivetools.services import SourceService

        source = self.repo.add_source(
            url="https://example.com/feed-raw",
            title="Raw Feed",
            source_type="email",
        )
        self.assertEqual(source.source_type, "email")

        fixed_type = SourceService.fix_source_type(source, session=self.session)
        self.assertEqual(fixed_type, SourceService.SOURCE_TYPE_EMAIL)
        self.assertEqual(source.source_type, SourceService.SOURCE_TYPE_EMAIL)

        # Verify DB value
        refreshed = self.session.get(SourcesTable, source.id)
        self.assertEqual(refreshed.source_type, SourceService.SOURCE_TYPE_EMAIL)

    def test_execute_fetch_fixes_lowercase_email_type_before_processing(self):
        """Verify _execute_fetch fixes 'email' to 'EMAIL' and routes to email fetch pipeline."""
        from linkarchivetools.services import SourceService
        from linkarchivetools.services import SourceService

        source = self.repo.add_source(
            url="imap.example.com",
            title="Email Source",
            source_type="email",
        )

        with patch.object(
            SourceService, "_execute_fetch_email", return_value={"success": True}
        ) as mock_email_fetch:
            res = SourceService.fetch_source(source.id, session=self.session)
            self.assertTrue(res.get("success"))
            mock_email_fetch.assert_called_once()
            # Verify source type was corrected in database
            self.session.expire_all()
            db_source = self.session.get(SourcesTable, source.id)
            self.assertEqual(db_source.source_type, SourceService.SOURCE_TYPE_EMAIL)

    def test_execute_fetch_fixes_unset_type_to_rss_before_processing(self):
        """Verify _execute_fetch fixes unset/None source_type to SOURCE_TYPE_RSS."""
        from linkarchivetools.services import SourceService
        from linkarchivetools.services import SourceService

        source = self.repo.add_source(
            url="https://example.com/rss-unset",
            title="Unset Source",
            source_type=None,
        )

        with patch.object(
            SourceService, "_execute_fetch_rss", return_value={"success": True}
        ) as mock_rss_fetch:
            res = SourceService.fetch_source(source.id, session=self.session)
            self.assertTrue(res.get("success"))
            mock_rss_fetch.assert_called_once()
            self.session.expire_all()
            db_source = self.session.get(SourcesTable, source.id)
            self.assertEqual(db_source.source_type, SourceService.SOURCE_TYPE_RSS)

    def test_execute_fetch_fixes_lowercase_parse_type_before_processing(self):
        """Verify _execute_fetch fixes 'parse' to 'PARSE' and routes to parse fetch pipeline."""
        from linkarchivetools.services import SourceService
        from linkarchivetools.services import SourceService

        source = self.repo.add_source(
            url="https://example.com/parse-lower",
            title="Parse Source",
            source_type="parse",
        )

        with patch.object(
            SourceService, "_execute_fetch_parse", return_value={"success": True}
        ) as mock_parse_fetch:
            res = SourceService.fetch_source(source.id, session=self.session)
            self.assertTrue(res.get("success"))
            mock_parse_fetch.assert_called_once()
            self.session.expire_all()
            db_source = self.session.get(SourcesTable, source.id)
            self.assertEqual(db_source.source_type, SourceService.SOURCE_TYPE_PARSE)


class TestSourceApiBatchAdd(unittest.TestCase):
    """
    Test suite for POST /api/sources/batch-add endpoint.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-batch-add",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.repo = SourceRepository(self.session)

    def tearDown(self):
        close_session()

    def _post(self, payload):
        return self.client.post(
            "/api/sources/batch-add",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_batch_add_rss_sources(self):
        """Adds two RSS URLs, returns added_count=2."""
        resp = self._post(
            {
                "sources": [
                    {"url": "https://example.com/feed1.xml", "source_type": "RSS"},
                    {"url": "https://example.com/feed2.xml", "source_type": "RSS"},
                ]
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["added_count"], 2)
        self.assertEqual(data["duplicate_count"], 0)
        # Both sources persisted
        self.assertIsNotNone(
            self.session.execute(
                __import__("sqlalchemy", fromlist=["select"])
                .select(SourcesTable)
                .where(SourcesTable.url == "https://example.com/feed1.xml")
            ).scalar()
        )

    def test_batch_add_no_source_type(self):
        """When source_type is omitted the stored type is None (auto-resolve later)."""
        resp = self._post({"sources": [{"url": "https://nodetype.example.com/feed"}]})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["added_count"], 1)
        added_type = data["added"][0]["source_type"]
        self.assertIsNone(added_type)

    def test_batch_add_explicit_parse_type(self):
        """PARSE source_type is stored correctly."""
        resp = self._post(
            {"sources": [{"url": "https://parse.example.com/", "source_type": "PARSE"}]}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["added"][0]["source_type"], "PARSE")

    def test_batch_add_duplicate_skipped(self):
        """Pre-existing URL is counted as duplicate, not re-added."""
        self.repo.add_source(url="https://dup.example.com/rss", title="Existing")
        resp = self._post(
            {
                "sources": [
                    {"url": "https://dup.example.com/rss", "source_type": "RSS"},
                    {"url": "https://new.example.com/rss"},
                ]
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["added_count"], 1)
        self.assertEqual(data["duplicate_count"], 1)

    def test_batch_add_empty_body_returns_400(self):
        """Missing or empty 'sources' list returns 400."""
        resp = self._post({})
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["success"])

    def test_batch_add_respects_100_limit(self):
        """Batches over 100 entries are saved to a file and queued as a background import job."""
        import os
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmpdir, patch.dict(
            os.environ, {"YAFR_IMPORT_DIR": tmpdir}
        ):
            sources = [{"url": f"https://flood.example.com/feed{i}"} for i in range(150)]
            resp = self._post({"sources": sources})
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data["success"])
            self.assertTrue(data["queued"])
            self.assertEqual(data["total_submitted"], 150)
            self.assertIn("job_id", data)

    def test_batch_add_invalid_source_type_stored_as_none(self):
        """An unrecognised source_type value is treated as NULL (not rejected)."""
        resp = self._post(
            {
                "sources": [
                    {"url": "https://weirdtype.example.com/", "source_type": "PODCAST"}
                ]
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["added_count"], 1)
        self.assertIsNone(data["added"][0]["source_type"])

    def test_batch_add_modal_button_present_in_sources_list(self):
        """The 'Add Multiple URLs' button appears in the sources list page."""
        self.repo.add_source(url="https://seed.example.com/rss", title="Seed")
        resp = self.client.get("/sources")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("batchAddSourcesModal", html)
        self.assertIn("Add Multiple URLs", html)


class TestRelatedUrlsDiscovery(unittest.TestCase):
    """
    Test suite for GET /api/sources/<source_id>/related-urls and related UI card.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-related-urls",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.repo = SourceRepository(self.session)
        self.source = self.repo.add_source(
            url="https://example.com/blog",
            title="Example Blog",
            source_type="RSS",
            enabled=True,
        )

    def tearDown(self):
        close_session()

    def test_related_urls_404_for_unknown_source(self):
        """GET /api/sources/99999/related-urls returns 404."""
        resp = self.client.get("/api/sources/99999/related-urls")
        self.assertEqual(resp.status_code, 404)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Source not found", data["error"])

    @patch("webtoolkit.BaseUrl")
    def test_related_urls_returns_unique_and_different_links(self, mock_base_url_cls):
        """Returns unique feeds and URLs that differ from source.url and deduplicates."""
        mock_instance = mock_base_url_cls.return_value
        mock_instance.get_feeds.return_value = [
            "https://example.com/blog",  # identical to source.url -> must be omitted
            "https://example.com/feed.xml",
            "https://example.com/feed.xml",  # duplicate feed -> must be deduplicated
            "",
            None,
        ]
        mock_instance.get_urls.return_value = {
            "link": "https://example.com/blog",  # identical to source.url -> omitted
            "link_request": "https://example.com/blog",  # identical -> omitted
            "link_feed": "https://example.com/feed.xml",  # already in feeds -> omitted
            "link_canonical": "https://example.com/canonical",
            "link_channel": "https://example.com/channel",
            "duplicate_canonical": "https://example.com/canonical",  # duplicate URL -> omitted
            "empty": None,
        }

        resp = self.client.get(f"/api/sources/{self.source.id}/related-urls")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source_id"], self.source.id)
        self.assertEqual(data["source_url"], "https://example.com/blog")

        # Feeds must contain only unique items different from source_url
        self.assertEqual(data["feeds"], ["https://example.com/feed.xml"])

        # URLs must contain unique items different from source_url and not in feeds
        expected_urls = [
            {"label": "link_canonical", "url": "https://example.com/canonical"},
            {"label": "link_channel", "url": "https://example.com/channel"},
        ]
        self.assertEqual(data["urls"], expected_urls)
        self.assertIsNone(data["error"])
        mock_instance.close.assert_called_once()

    @patch("webtoolkit.BaseUrl")
    def test_related_urls_handles_network_error_gracefully(self, mock_base_url_cls):
        """Network/DNS or BaseUrl errors are caught and returned in error field."""
        mock_base_url_cls.side_effect = RuntimeError("DNS resolution failed")

        resp = self.client.get(f"/api/sources/{self.source.id}/related-urls")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["feeds"], [])
        self.assertEqual(data["urls"], [])
        self.assertIn("DNS resolution failed", data["error"])

    def test_source_detail_html_contains_related_urls_section_for_rss(self):
        """Detail screen for RSS source includes related URLs discovery card and button."""
        resp = self.client.get(f"/sources/{self.source.id}")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("related-urls-card", html)
        self.assertIn('id="btn-discover-urls"', html)
        self.assertIn("Related & Discovered URLs", html)

    def test_source_detail_html_omits_related_urls_for_email_source(self):
        """Detail screen for EMAIL source does not include related URLs discovery card."""
        email_source = self.repo.add_source(
            url="imap://user:pass@imap.example.com",
            title="Email Source",
            source_type="EMAIL",
        )
        resp = self.client.get(f"/sources/{email_source.id}")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertNotIn("related-urls-card", html)
        self.assertNotIn('id="btn-discover-urls"', html)
