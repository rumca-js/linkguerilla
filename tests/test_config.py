"""
Unit and integration tests for ConfigurationView, /api/config endpoints,
and enable_* feature flag toggles (enable_background_jobs, enable_crawling, enable_social_data).
"""

import json
import unittest
from linkarchivetools.services.configurationentry import ConfigurationEntryService
from yafr.app import create_app
from yafr.db import ConfigRepository, close_session, get_session
from yafr.workers.job_executor import JobExecutor


class TestConfigurationFeatures(unittest.TestCase):
    """
    Test suite for enable_* feature toggles in ConfigurationEntryService and ConfigRepository.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-config",
            }
        )
        self.session = get_session()
        self.config_repo = ConfigRepository(self.session)

    def tearDown(self):
        close_session()

    def test_default_feature_flags(self):
        """Verifies default values for enable_* flags."""
        features = ConfigurationEntryService(session=self.session).get_feature_flags()
        self.assertIn("enable_background_jobs", features)
        self.assertIn("enable_crawling", features)
        self.assertIn("enable_social_data", features)
        self.assertTrue(features["enable_background_jobs"])
        self.assertTrue(features["enable_social_data"])
        self.assertFalse(features["enable_crawling"])

    def test_set_feature_flag_explicit(self):
        """Verifies setting feature flag to specific boolean values."""
        svc = ConfigurationEntryService(session=self.session)
        canonical, state = svc.set_feature_flag("enable_crawling", enabled=True)
        self.session.commit()
        self.assertEqual(canonical, "enable_crawling")
        self.assertTrue(state)

        config = self.config_repo.get_config()
        self.assertTrue(config.enable_crawling)

        canonical, state = svc.set_feature_flag("crawling", enabled=False)
        self.session.commit()
        self.assertEqual(canonical, "enable_crawling")
        self.assertFalse(state)

        config = self.config_repo.get_config()
        self.assertFalse(config.enable_crawling)

    def test_set_feature_flag_toggle(self):
        """Verifies toggling feature flag when enabled argument is omitted."""
        svc = ConfigurationEntryService(session=self.session)
        config = self.config_repo.get_config()
        initial_bg = config.enable_background_jobs

        canonical, new_state = svc.set_feature_flag("background-jobs", enabled=None)
        self.session.commit()
        self.assertEqual(canonical, "enable_background_jobs")
        self.assertEqual(new_state, not initial_bg)

        # Toggle again
        _, toggled_back = svc.set_feature_flag(
            "enable_background_jobs", enabled=None
        )
        self.session.commit()
        self.assertEqual(toggled_back, initial_bg)

    def test_unknown_feature_flag_raises_error(self):
        """Verifies that setting an unknown feature flag raises ValueError."""
        with self.assertRaises(ValueError):
            ConfigurationEntryService(session=self.session).set_feature_flag(
                "non_existent_feature"
            )


class TestConfigurationWebAndApi(unittest.TestCase):
    """
    Test suite for Configuration HTML views and /api/config endpoints.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-config-web",
            }
        )
        self.client = self.app.test_client()
        self.session = get_session()
        self.config_repo = ConfigRepository(self.session)

    def tearDown(self):
        close_session()

    def test_configuration_view_renders_enable_fields(self):
        """GET /configuration renders switches for enable_background_jobs, enable_crawling, enable_social_data, and accept_* links."""
        res = self.client.get("/configuration")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        self.assertIn("enable_background_jobs", html)
        self.assertIn("enable_crawling", html)
        self.assertIn("enable_social_data", html)
        self.assertIn("Enable Background Jobs", html)
        self.assertIn("Enable Crawling", html)
        self.assertIn("Enable Social Data", html)
        self.assertIn("accept_domain_links", html)
        self.assertIn("accept_non_domain_links", html)
        self.assertIn("Accept Domain Links", html)
        self.assertIn("Accept Non-Domain Links", html)

    def test_post_configuration_updates_enable_fields(self):
        """POST /configuration persists updated enable_* and accept_* checkbox states."""
        # Uncheck enable_background_jobs, check enable_crawling and accept_non_domain_links
        res = self.client.post(
            "/configuration",
            data={
                "instance_title": "Custom YAFR",
                "enable_crawling": "on",
                "enable_social_data": "on",
                "accept_non_domain_links": "on",
                # enable_background_jobs omitted -> should become False
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)

        config = self.config_repo.get_config()
        self.assertFalse(config.enable_background_jobs)
        self.assertTrue(config.enable_crawling)
        self.assertTrue(config.enable_social_data)
        self.assertTrue(config.accept_non_domain_links)

    def test_configuration_view_renders_retention_fields(self):
        """GET /configuration renders inputs for days_to_remove_links, days_to_remove_stale_entries, and removal switches."""
        res = self.client.get("/configuration")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        self.assertIn("days_to_remove_links", html)
        self.assertIn("days_to_remove_stale_entries", html)
        self.assertIn("Days to Remove Links", html)
        self.assertIn("Days to Remove Stale Dead Entries", html)
        self.assertIn("allow_remove_permanent_entries", html)
        self.assertIn("allow_remove_bookmarked_entries", html)
        self.assertIn("allow_remove_votes_entries", html)
        self.assertIn("remove_entry_vote_threshold", html)

    def test_post_configuration_updates_retention_fields(self):
        """POST /configuration persists updated days_to_remove_links, days_to_remove_stale_entries, and removal switches."""
        res = self.client.post(
            "/configuration",
            data={
                "days_to_remove_links": "45",
                "days_to_remove_stale_entries": "14",
                "allow_remove_permanent_entries": "on",
                "allow_remove_bookmarked_entries": "on",
                "allow_remove_votes_entries": "on",
                "remove_entry_vote_threshold": "10",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)

        config = self.config_repo.get_config()
        self.assertEqual(config.days_to_remove_links, 45)
        self.assertEqual(config.days_to_remove_stale_entries, 14)
        self.assertTrue(config.allow_remove_permanent_entries)
        self.assertTrue(config.allow_remove_bookmarked_entries)
        self.assertTrue(config.allow_remove_votes_entries)
        self.assertEqual(config.remove_entry_vote_threshold, 10)

    def test_configuration_view_uses_user_config_for_display_fields(self):
        """GET /configuration renders moved display options from UserConfig instead of ConfigurationEntry."""
        from linkarchivetools.services.userconfig import UserConfigService

        config = self.config_repo.get_config()
        config.display_style = "style-dark"
        config.display_type = "gallery"
        config.links_per_page = 99
        config.sources_per_page = 88
        config.entries_visit_alpha = 0.25
        config.entries_dead_alpha = 0.35
        config.show_icons = False

        user_config = UserConfigService(self.session).get_default_config()
        user_config.display_style = "style-light"
        user_config.display_type = "compact"
        user_config.links_per_page = 42
        user_config.sources_per_page = 17
        user_config.entries_visit_alpha = 0.85
        user_config.entries_dead_alpha = 0.55
        user_config.show_icons = True
        user_config.small_icons = True
        user_config.thumbnails_as_icons = True
        user_config.highlight_bookmarks = True
        user_config.click_behavior_modal_window = True
        self.session.commit()

        res = self.client.get("/configuration")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        self.assertIn('id="style_style-light" value="style-light" checked', html)
        self.assertNotIn('id="style_style-dark" value="style-dark" checked', html)
        self.assertIn('id="dt_compact" value="compact" checked', html)
        self.assertNotIn('id="dt_gallery" value="gallery" checked', html)
        self.assertIn('id="links_per_page" name="links_per_page" min="5" max="500" value="42"', html)
        self.assertIn('id="sources_per_page" name="sources_per_page" min="5" max="500" value="17"', html)
        self.assertIn('id="entries_visit_alpha" name="entries_visit_alpha" value="0.85"', html)
        self.assertIn('id="entries_dead_alpha" name="entries_dead_alpha" value="0.55"', html)
        self.assertIn('id="show_icons" name="show_icons" checked', html)
        self.assertIn('id="small_icons" name="small_icons" checked', html)
        self.assertIn('id="thumbnails_as_icons" name="thumbnails_as_icons" checked', html)
        self.assertIn('id="highlight_bookmarks" name="highlight_bookmarks" checked', html)
        self.assertIn('id="click_behavior_modal_window" name="click_behavior_modal_window" checked', html)

    def test_post_configuration_updates_user_config_fields(self):
        """POST /configuration persists moved display fields to UserConfig."""
        from linkarchivetools.services.userconfig import UserConfigService

        res = self.client.post(
            "/configuration",
            data={
                "display_style": "style-light",
                "display_type": "search-engine",
                "links_per_page": "50",
                "sources_per_page": "30",
                "entries_visit_alpha": "0.75",
                "entries_dead_alpha": "0.45",
                "small_icons": "on",
                "highlight_bookmarks": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)

        user_config = UserConfigService(self.session).get_default_config()
        self.assertEqual(user_config.display_style, "style-light")
        self.assertEqual(user_config.display_type, "search-engine")
        self.assertEqual(user_config.links_per_page, 50)
        self.assertEqual(user_config.sources_per_page, 30)
        self.assertAlmostEqual(user_config.entries_visit_alpha, 0.75)
        self.assertAlmostEqual(user_config.entries_dead_alpha, 0.45)
        self.assertFalse(user_config.show_icons)
        self.assertTrue(user_config.small_icons)
        self.assertTrue(user_config.highlight_bookmarks)

    def test_api_get_features(self):
        """GET /api/config/features returns full dictionary of feature flags."""
        res = self.client.get("/api/config/features")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertIn("features", data)
        self.assertIn("enable_background_jobs", data["features"])
        self.assertIn("enable_crawling", data["features"])
        self.assertIn("enable_social_data", data["features"])

    def test_api_manage_feature_get(self):
        """GET /api/config/enable/<feature> returns single feature state."""
        res = self.client.get("/api/config/enable/background_jobs")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["feature"], "enable_background_jobs")
        self.assertTrue(data["enabled"])

    def test_api_manage_feature_post_explicit(self):
        """POST /api/config/enable/<feature> with payload updates feature state."""
        res = self.client.post(
            "/api/config/enable/crawling",
            json={"enabled": True},
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["feature"], "enable_crawling")
        self.assertTrue(data["enabled"])

        config = self.config_repo.get_config()
        self.assertTrue(config.enable_crawling)

    def test_api_manage_feature_post_toggle(self):
        """POST /api/config/enable/<feature> without payload toggles current state."""
        config = self.config_repo.get_config()
        current = config.enable_background_jobs

        res = self.client.post("/api/config/enable/enable_background_jobs")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["enabled"], not current)

    def test_api_convenience_endpoints(self):
        """POST convenience endpoints for background-jobs, social-data, and crawling."""
        # 1. Background jobs
        res1 = self.client.post(
            "/api/config/enable-background-jobs", json={"enabled": False}
        )
        self.assertEqual(res1.status_code, 200)
        self.assertFalse(res1.get_json()["enabled"])

        # 2. Social data
        res2 = self.client.post(
            "/api/config/enable-social-data", json={"enabled": False}
        )
        self.assertEqual(res2.status_code, 200)
        self.assertFalse(res2.get_json()["enabled"])

        # 3. Crawling
        res3 = self.client.post("/api/config/enable-crawling", json={"enabled": True})
        self.assertEqual(res3.status_code, 200)
        self.assertTrue(res3.get_json()["enabled"])

    def test_api_update_display_type_compact_and_links_only(self):
        """POST /api/user-config/display-type accepts compact and links-only."""
        res_compact = self.client.post(
            "/api/user-config/display-type", json={"display_type": "compact"}
        )
        self.assertEqual(res_compact.status_code, 200)
        self.assertEqual(res_compact.get_json()["display_type"], "compact")

        res_links = self.client.post(
            "/api/user-config/display-type", json={"display_type": "links-only"}
        )
        self.assertEqual(res_links.status_code, 200)
        self.assertEqual(res_links.get_json()["display_type"], "links-only")

    def test_api_config_display_endpoints_removed(self):
        """Removed display endpoints on /api/config return 404."""
        self.assertEqual(
            self.client.post("/api/config/style", json={"display_style": "style-light"}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/config/display-type", json={"display_type": "compact"}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/config/preset", json={"preset": "gallery"}).status_code,
            404,
        )

    def test_api_user_config_crud_preset_and_reset(self):
        """GET/POST /api/user-config endpoints manage UserConfig."""
        res_get = self.client.get("/api/user-config")
        self.assertEqual(res_get.status_code, 200)
        data = res_get.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user_config"]["display_style"], "style-dark")

        res_style = self.client.post(
            "/api/user-config/style", json={"display_style": "style-light"}
        )
        self.assertEqual(res_style.status_code, 200)
        self.assertEqual(res_style.get_json()["display_style"], "style-light")

        res_preset = self.client.post(
            "/api/user-config/preset", json={"preset": "search-engine"}
        )
        self.assertEqual(res_preset.status_code, 200)
        self.assertEqual(res_preset.get_json()["display_type"], "search-engine")

        res_update = self.client.post(
            "/api/user-config/update", json={"links_per_page": 60}
        )
        self.assertEqual(res_update.status_code, 200)

        res_reset = self.client.post("/api/user-config/reset", json={})
        self.assertEqual(res_reset.status_code, 200)

        res_after = self.client.get("/api/user-config").get_json()
        self.assertEqual(res_after["user_config"]["display_style"], "style-dark")
        self.assertEqual(res_after["user_config"]["display_type"], "gallery")
        self.assertEqual(res_after["user_config"]["links_per_page"], 25)


class TestInstanceConfigAndConsoleTitles(unittest.TestCase):
    """
    Test suite for centralized instance title, description, and console titles.
    """

    def test_default_config_constants(self):
        """Verifies default values and aliases in yafr.config."""
        import yafr.config as config_mod
        from yafr.config import Config

        self.assertEqual(Config.INSTANCE_TITLE, "LinkGuerilla")
        self.assertEqual(Config.INSTANCE_DESCRIPTION, "Link manager and aggregator")
        self.assertEqual(Config.APP_NAME, "LinkGuerilla")
        self.assertEqual(Config.APP_DESCRIPTION, "Link manager and aggregator")
        self.assertEqual(
            Config.APP_CONSOLE_TITLE,
            "LinkGuerilla - Link manager and aggregator",
        )
        self.assertEqual(
            Config.WORKER_CONSOLE_TITLE,
            "LinkGuerilla - Background Task Processor",
        )

        # Module-level exported constants
        self.assertEqual(config_mod.INSTANCE_TITLE, Config.INSTANCE_TITLE)
        self.assertEqual(config_mod.INSTANCE_DESCRIPTION, Config.INSTANCE_DESCRIPTION)
        self.assertEqual(config_mod.APP_NAME, Config.APP_NAME)
        self.assertEqual(config_mod.APP_DESCRIPTION, Config.APP_DESCRIPTION)
        self.assertEqual(config_mod.APP_CONSOLE_TITLE, Config.APP_CONSOLE_TITLE)
        self.assertEqual(config_mod.WORKER_CONSOLE_TITLE, Config.WORKER_CONSOLE_TITLE)

    def test_set_console_title_runs_safely(self):
        """Verifies set_console_title executes cleanly without raising exceptions."""
        from yafr.config import set_console_title

        # Should execute safely in both TTY and non-TTY test environments
        set_console_title("Test Title")
        set_console_title("")

    def test_shared_context_defaults(self):
        """Verifies get_shared_context provides app_name and app_tagline from Config."""
        from yafr.app import create_app
        from yafr.config import Config
        from yafr.web.shared import get_shared_context

        app = create_app({"TESTING": True, "DATABASE_PATH": ":memory:"})
        with app.app_context():
            context = get_shared_context()
            self.assertEqual(context["app_name"], Config.INSTANCE_TITLE)
            self.assertEqual(context["app_tagline"], Config.INSTANCE_DESCRIPTION)

    def test_display_constants_match_linkarchivetools(self):
        """Verifies DISPLAY_TYPE and DISPLAY_STYLE in yafr.web.shared match linkarchivetools."""
        from linkarchivetools.services.configurationentry import ConfigurationEntryService
        import yafr.web.shared as shared

        # Display Styles
        self.assertEqual(
            shared.DISPLAY_STYLE_LIGHT, ConfigurationEntryService.DISPLAY_STYLE_LIGHT
        )
        self.assertEqual(
            shared.DISPLAY_STYLE_DARK, ConfigurationEntryService.DISPLAY_STYLE_DARK
        )
        self.assertIs(
            shared.DISPLAY_STYLE_LIGHT, ConfigurationEntryService.DISPLAY_STYLE_LIGHT
        )
        self.assertIs(
            shared.DISPLAY_STYLE_DARK, ConfigurationEntryService.DISPLAY_STYLE_DARK
        )

        # Display Types
        self.assertEqual(
            shared.DISPLAY_TYPE_STANDARD,
            ConfigurationEntryService.DISPLAY_TYPE_STANDARD,
        )
        self.assertEqual(
            shared.DISPLAY_TYPE_GALLERY, ConfigurationEntryService.DISPLAY_TYPE_GALLERY
        )
        self.assertEqual(
            shared.DISPLAY_TYPE_SEARCH_ENGINE,
            ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
        )
        self.assertEqual(
            shared.DISPLAY_TYPE_CONTENT_CENTRIC,
            ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
        )
        self.assertEqual(
            shared.DISPLAY_TYPE_COMPACT,
            ConfigurationEntryService.DISPLAY_TYPE_COMPACT,
        )
        self.assertEqual(
            shared.DISPLAY_TYPE_LINKS_ONLY,
            ConfigurationEntryService.DISPLAY_TYPE_LINKS_ONLY,
        )
        self.assertIs(
            shared.DISPLAY_TYPE_STANDARD,
            ConfigurationEntryService.DISPLAY_TYPE_STANDARD,
        )
        self.assertIs(
            shared.DISPLAY_TYPE_GALLERY, ConfigurationEntryService.DISPLAY_TYPE_GALLERY
        )
        self.assertIs(
            shared.DISPLAY_TYPE_SEARCH_ENGINE,
            ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
        )
        self.assertIs(
            shared.DISPLAY_TYPE_CONTENT_CENTRIC,
            ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
        )
        self.assertIs(
            shared.DISPLAY_TYPE_COMPACT,
            ConfigurationEntryService.DISPLAY_TYPE_COMPACT,
        )
        self.assertIs(
            shared.DISPLAY_TYPE_LINKS_ONLY,
            ConfigurationEntryService.DISPLAY_TYPE_LINKS_ONLY,
        )

        # Check DISPLAY_TYPES list includes compact and links-only
        display_type_ids = [dt["id"] for dt in shared.DISPLAY_TYPES]
        self.assertIn("compact", display_type_ids)
        self.assertIn("links-only", display_type_ids)

        # Display Presets
        self.assertEqual(
            shared.CONFIGURATION_SEARCH_ENGINE,
            ConfigurationEntryService.CONFIGURATION_SEARCH_ENGINE,
        )
        self.assertEqual(
            shared.CONFIGURATION_GALLERY,
            ConfigurationEntryService.CONFIGURATION_GALLERY,
        )
        self.assertEqual(
            shared.CONFIGURATION_NEWS, ConfigurationEntryService.CONFIGURATION_NEWS
        )
        self.assertIs(
            shared.CONFIGURATION_SEARCH_ENGINE,
            ConfigurationEntryService.CONFIGURATION_SEARCH_ENGINE,
        )
        self.assertIs(
            shared.CONFIGURATION_GALLERY,
            ConfigurationEntryService.CONFIGURATION_GALLERY,
        )
        self.assertIs(
            shared.CONFIGURATION_NEWS, ConfigurationEntryService.CONFIGURATION_NEWS
        )


class TestUserConfigServiceAndStartup(unittest.TestCase):
    """
    Test suite for UserConfigRepository, YAFR UserConfigService, and startup initialization.
    """

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": ":memory:",
                "SECRET_KEY": "test-key-user-config",
            }
        )
        self.session = get_session()

    def tearDown(self):
        close_session()

    def test_startup_initializes_default_user_and_yafr_defaults(self):
        """create_app() ensures default User and UserConfig exist with YAFR defaults."""
        from linkarchivetools.services.userconfig import UserConfigService as LinkUserConfigService

        user_config = LinkUserConfigService(self.session).get_default_config()
        self.assertIsNotNone(user_config)
        self.assertEqual(user_config.display_style, "style-dark")
        self.assertEqual(user_config.display_type, "gallery")
        self.assertEqual(user_config.links_per_page, 25)
        self.assertEqual(user_config.sources_per_page, 25)
        self.assertAlmostEqual(user_config.entries_visit_alpha, 0.6)
        self.assertAlmostEqual(user_config.entries_dead_alpha, 0.4)
        self.assertTrue(user_config.show_icons)

    def test_user_config_service_presets_and_reset(self):
        """UserConfigService applies presets and resets to YAFR defaults."""
        from linkarchivetools.services.userconfig import UserConfigService

        svc = UserConfigService(session=self.session)
        uc = svc.apply_preset("search-engine")
        self.session.commit()
        self.assertEqual(uc.display_type, "search-engine")
        self.assertFalse(uc.show_icons)
        self.assertTrue(uc.small_icons)

        uc = svc.update(
            {"display_style": "style-light", "links_per_page": "75"}
        )
        self.session.commit()
        self.assertEqual(uc.display_style, "style-light")
        self.assertEqual(uc.links_per_page, 75)

        uc = svc.reset_defaults()
        self.session.commit()
        self.assertEqual(uc.display_style, "style-dark")
        self.assertEqual(uc.display_type, "gallery")
        self.assertEqual(uc.links_per_page, 25)
        self.assertTrue(uc.show_icons)

    def test_base_entries_and_sources_read_from_user_config(self):
        """base.html, /entries, and /sources render theme, alphas, and layout from UserConfig."""
        from linkarchivetools.services.userconfig import UserConfigService

        UserConfigService(session=self.session).update(
            {
                "display_style": "style-light",
                "display_type": "compact",
                "entries_visit_alpha": 0.77,
                "entries_dead_alpha": 0.33,
            }
        )
        self.session.commit()
        client = self.app.test_client()

        res_entries = client.get("/entries")
        self.assertEqual(res_entries.status_code, 200)
        html_entries = res_entries.get_data(as_text=True)
        self.assertIn('data-bs-theme="light"', html_entries)
        self.assertIn("--yafr-visit-alpha: 0.77;", html_entries)
        self.assertIn("--yafr-dead-alpha: 0.33;", html_entries)

        res_sources = client.get("/sources")
        self.assertEqual(res_sources.status_code, 200)
        html_sources = res_sources.get_data(as_text=True)
        self.assertIn('data-bs-theme="light"', html_sources)

    def test_data_export_path_seeded_and_editable(self):
        """ConfigurationEntry.data_export_path is seeded by default, rendered, and editable."""
        from yafr.config import Config

        config = ConfigRepository(self.session).get_config()
        self.assertEqual(config.data_export_path, str(Config.get_export_dir()))

        client = self.app.test_client()
        res_get = client.get("/configuration")
        self.assertEqual(res_get.status_code, 200)
        self.assertIn('name="data_export_path"', res_get.get_data(as_text=True))

        res_post = client.post(
            "/configuration",
            data={"data_export_path": "/tmp/custom-yafr-exports"},
            follow_redirects=True,
        )
        self.assertEqual(res_post.status_code, 200)
        self.assertEqual(
            ConfigRepository(self.session).get_config().data_export_path,
            "/tmp/custom-yafr-exports",
        )


if __name__ == "__main__":
    unittest.main()
