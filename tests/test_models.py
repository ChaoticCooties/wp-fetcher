"""Tests for data models."""

import pytest
from datetime import datetime

from wp_fetcher.models import PluginInfo, PluginFilters, DownloadResult


class TestPluginInfo:
    def test_minimal_fields(self):
        plugin = PluginInfo(slug="test-plugin", name="Test Plugin", version="1.0.0")
        assert plugin.slug == "test-plugin"
        assert plugin.name == "Test Plugin"
        assert plugin.version == "1.0.0"
        assert plugin.tags == {}

    def test_coerce_false_to_none(self):
        """WordPress API returns False instead of null for some string fields."""
        plugin = PluginInfo(
            slug="test", name="Test", version="1.0",
            requires=False, tested=False, requires_php=False,
        )
        assert plugin.requires is None
        assert plugin.tested is None
        assert plugin.requires_php is None

    def test_coerce_tags_list_to_dict(self):
        """WordPress API returns [] instead of {} for empty tags."""
        plugin = PluginInfo(slug="test", name="Test", version="1.0", tags=[])
        assert plugin.tags == {}

    def test_coerce_tags_none_to_dict(self):
        plugin = PluginInfo(slug="test", name="Test", version="1.0", tags=None)
        assert plugin.tags == {}

    def test_full_plugin_data(self):
        plugin = PluginInfo(
            slug="contact-form-7",
            name="Contact Form 7",
            version="6.1.5",
            author="Rock Lobster",
            active_installs=10_000_000,
            downloaded=500_000_000,
            rating=80,
            num_ratings=2000,
            last_updated=datetime(2024, 6, 1),
            tags={"contact": "contact", "form": "form"},
        )
        assert plugin.active_installs == 10_000_000
        assert plugin.tags["contact"] == "contact"


class TestPluginFilters:
    def test_defaults(self):
        filters = PluginFilters()
        assert filters.min_active_installs == 1000
        assert filters.min_last_updated == "2023-01-01"
        assert filters.include_tags == []
        assert filters.exclude_slugs == []

    def test_min_last_updated_date_property(self):
        filters = PluginFilters(min_last_updated="2024-06-15")
        assert filters.min_last_updated_date == datetime(2024, 6, 15)

    def test_custom_filters(self):
        filters = PluginFilters(
            min_active_installs=5000,
            max_active_installs=1_000_000,
            include_tags=["security"],
            exclude_slugs=["bad-plugin"],
        )
        assert filters.min_active_installs == 5000
        assert filters.max_active_installs == 1_000_000
        assert "security" in filters.include_tags
        assert "bad-plugin" in filters.exclude_slugs


class TestDownloadResult:
    def test_success(self):
        result = DownloadResult(
            slug="test", version="1.0", success=True,
            local_path="/tmp/test/1.0", file_size_bytes=1024,
        )
        assert result.success
        assert result.local_path == "/tmp/test/1.0"

    def test_failure(self):
        result = DownloadResult(
            slug="test", version="1.0", success=False,
            error="404 Not Found",
        )
        assert not result.success
        assert "404" in result.error
