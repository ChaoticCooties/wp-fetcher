"""Tests for the WordPress plugin client."""

import asyncio
import pytest
from pathlib import Path

from wp_fetcher.client import WordPressPluginClient
from wp_fetcher.models import PluginFilters


@pytest.fixture
def tmp_plugins_dir(tmp_path):
    return tmp_path / "plugins"


@pytest.fixture
def client(tmp_plugins_dir):
    return WordPressPluginClient(plugins_dir=tmp_plugins_dir, concurrency=2)


class TestClientInit:
    def test_creates_plugins_dir(self, tmp_plugins_dir):
        assert not tmp_plugins_dir.exists()
        WordPressPluginClient(plugins_dir=tmp_plugins_dir)
        assert tmp_plugins_dir.exists()

    def test_default_concurrency(self, tmp_plugins_dir):
        client = WordPressPluginClient(plugins_dir=tmp_plugins_dir)
        assert client.concurrency == 10

    def test_custom_concurrency(self, tmp_plugins_dir):
        client = WordPressPluginClient(plugins_dir=tmp_plugins_dir, concurrency=5)
        assert client.concurrency == 5


class TestGetPluginInfo:
    def test_existing_plugin(self, client):
        plugin = asyncio.run(client.get_plugin_info("classic-editor"))
        assert plugin is not None
        assert plugin.slug == "classic-editor"
        assert plugin.version is not None

    def test_nonexistent_plugin(self, client):
        plugin = asyncio.run(client.get_plugin_info("this-plugin-does-not-exist-xyz-123"))
        assert plugin is None


class TestListPlugins:
    def test_list_returns_plugins(self, client):
        plugins, total_pages = asyncio.run(client.list_plugins(page=1, per_page=5))
        assert len(plugins) > 0
        assert total_pages > 0

    def test_list_browse_popular(self, client):
        plugins, _ = asyncio.run(client.list_plugins(browse="popular", per_page=5))
        assert len(plugins) > 0

    def test_list_browse_new(self, client):
        plugins, _ = asyncio.run(client.list_plugins(browse="new", per_page=5))
        assert len(plugins) > 0


class TestDownloadPlugin:
    def test_download_small_plugin(self, client):
        plugin = asyncio.run(client.get_plugin_info("classic-editor"))
        assert plugin is not None

        result = asyncio.run(client.download_plugin(plugin))
        assert result.success
        assert result.local_path is not None
        assert Path(result.local_path).exists()
        assert result.file_size_bytes > 0

    def test_download_skips_existing(self, client):
        plugin = asyncio.run(client.get_plugin_info("classic-editor"))

        result1 = asyncio.run(client.download_plugin(plugin))
        assert result1.success

        result2 = asyncio.run(client.download_plugin(plugin))
        assert result2.success
        assert result2.file_size_bytes == 0  # skipped, no re-download


class TestGetPluginPath:
    def test_returns_none_for_missing(self, client):
        assert client.get_plugin_path("nonexistent", "1.0") is None

    def test_returns_path_after_download(self, client):
        plugin = asyncio.run(client.get_plugin_info("classic-editor"))
        asyncio.run(client.download_plugin(plugin))

        path = client.get_plugin_path("classic-editor", plugin.version)
        assert path is not None
        assert path.exists()


class TestIterAllPlugins:
    def test_iter_with_max_plugins(self, client):
        async def run():
            plugins = []
            async for plugin in client.iter_all_plugins(max_plugins=3):
                plugins.append(plugin)
            return plugins

        plugins = asyncio.run(run())
        assert len(plugins) == 3

    def test_iter_with_strict_filters(self, client):
        async def run():
            filters = PluginFilters(min_active_installs=5_000_000)
            plugins = []
            async for plugin in client.iter_all_plugins(filters=filters, max_plugins=5):
                plugins.append(plugin)
            return plugins

        plugins = asyncio.run(run())
        for p in plugins:
            assert p.active_installs >= 5_000_000
