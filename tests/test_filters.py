"""Tests for plugin filtering logic."""

import pytest
from datetime import datetime

from wp_fetcher.client import plugin_matches_filters
from wp_fetcher.models import PluginInfo, PluginFilters


def make_plugin(**overrides) -> PluginInfo:
    defaults = dict(
        slug="test-plugin",
        name="Test Plugin",
        version="1.0.0",
        active_installs=5000,
        downloaded=100_000,
        rating=80,
        num_ratings=50,
        last_updated=datetime(2024, 6, 1),
        tags={"security": "security"},
    )
    defaults.update(overrides)
    return PluginInfo(**defaults)


class TestPluginMatchesFilters:
    def test_passes_default_filters(self):
        plugin = make_plugin()
        filters = PluginFilters()
        assert plugin_matches_filters(plugin, filters)

    def test_excluded_by_slug(self):
        plugin = make_plugin(slug="bad-plugin")
        filters = PluginFilters(exclude_slugs=["bad-plugin"])
        assert not plugin_matches_filters(plugin, filters)

    def test_included_by_slug_overrides_other_filters(self):
        plugin = make_plugin(slug="special", active_installs=1)
        filters = PluginFilters(
            min_active_installs=10000,
            include_slugs=["special"],
        )
        assert plugin_matches_filters(plugin, filters)

    def test_excluded_by_low_installs(self):
        plugin = make_plugin(active_installs=50)
        filters = PluginFilters(min_active_installs=1000)
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_high_installs(self):
        plugin = make_plugin(active_installs=5_000_000)
        filters = PluginFilters(max_active_installs=1_000_000)
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_old_update(self):
        plugin = make_plugin(last_updated=datetime(2020, 1, 1))
        filters = PluginFilters(min_last_updated="2023-01-01")
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_low_downloads(self):
        plugin = make_plugin(downloaded=10)
        filters = PluginFilters(min_downloads=1000)
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_low_rating(self):
        plugin = make_plugin(rating=30)
        filters = PluginFilters(min_rating=50)
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_few_ratings(self):
        plugin = make_plugin(num_ratings=2)
        filters = PluginFilters(min_num_ratings=10)
        assert not plugin_matches_filters(plugin, filters)

    def test_excluded_by_missing_include_tag(self):
        plugin = make_plugin(tags={"ecommerce": "ecommerce"})
        filters = PluginFilters(include_tags=["security"])
        assert not plugin_matches_filters(plugin, filters)

    def test_passes_with_matching_include_tag(self):
        plugin = make_plugin(tags={"security": "security", "firewall": "firewall"})
        filters = PluginFilters(include_tags=["security"])
        assert plugin_matches_filters(plugin, filters)

    def test_excluded_by_exclude_tag(self):
        plugin = make_plugin(tags={"spam": "spam"})
        filters = PluginFilters(exclude_tags=["spam"])
        assert not plugin_matches_filters(plugin, filters)

    def test_none_installs_passes(self):
        plugin = make_plugin(active_installs=None)
        filters = PluginFilters(min_active_installs=1000)
        assert plugin_matches_filters(plugin, filters)

    def test_none_rating_passes(self):
        plugin = make_plugin(rating=None)
        filters = PluginFilters(min_rating=50)
        assert plugin_matches_filters(plugin, filters)

    def test_empty_tags_with_exclude(self):
        plugin = make_plugin(tags={})
        filters = PluginFilters(exclude_tags=["spam"])
        assert plugin_matches_filters(plugin, filters)
