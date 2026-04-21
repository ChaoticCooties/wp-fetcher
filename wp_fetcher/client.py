"""WordPress.org plugin API client and downloader."""

import asyncio
import logging
import random
import shutil
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator, Optional

import httpx

from .models import DownloadResult, PluginFilters, PluginInfo

logger = logging.getLogger(__name__)

WP_API_BASE = "https://api.wordpress.org/plugins/info/1.2/"
WP_DOWNLOAD_BASE = "https://downloads.wordpress.org/plugin/"


def plugin_matches_filters(plugin: PluginInfo, filters: PluginFilters) -> bool:
    """Check if a plugin matches the configured filters."""
    if filters.include_slugs and plugin.slug in filters.include_slugs:
        return True

    if plugin.slug in filters.exclude_slugs:
        return False

    if plugin.last_updated:
        if plugin.last_updated < filters.min_last_updated_date:
            return False

    if plugin.active_installs is not None:
        if plugin.active_installs < filters.min_active_installs:
            return False
        if filters.max_active_installs and plugin.active_installs > filters.max_active_installs:
            return False

    if plugin.downloaded is not None:
        if plugin.downloaded < filters.min_downloads:
            return False

    if plugin.rating is not None:
        if plugin.rating < filters.min_rating:
            return False

    if plugin.num_ratings is not None:
        if plugin.num_ratings < filters.min_num_ratings:
            return False

    if filters.include_tags:
        plugin_tags = set(plugin.tags.keys()) if plugin.tags else set()
        if not plugin_tags.intersection(filters.include_tags):
            return False

    if filters.exclude_tags and plugin.tags:
        plugin_tags = set(plugin.tags.keys())
        if plugin_tags.intersection(filters.exclude_tags):
            return False

    return True


class WordPressPluginClient:
    """Client for fetching and downloading WordPress plugins from wordpress.org."""

    def __init__(
        self,
        plugins_dir: str | Path = "./plugins",
        concurrency: int = 10,
        timeout: int = 60,
    ):
        self.plugins_dir = Path(plugins_dir)
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.concurrency = concurrency
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(concurrency)

    async def get_plugin_info(self, slug: str) -> Optional[PluginInfo]:
        """Get information about a specific plugin."""
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                response = await client.get(
                    WP_API_BASE,
                    params={"action": "plugin_information", "slug": slug},
                )
                response.raise_for_status()
                data = response.json()

                if not data or "error" in data:
                    return None

                if data.get("last_updated"):
                    try:
                        data["last_updated"] = datetime.fromisoformat(
                            data["last_updated"].replace(" ", "T")
                        )
                    except (ValueError, AttributeError):
                        data["last_updated"] = None

                return PluginInfo(**data)
            except Exception as e:
                logger.error(f"Failed to get plugin info for {slug}: {e}")
                return None

    async def list_plugins(
        self,
        page: int = 1,
        per_page: int = 250,
        browse: str = "updated",
    ) -> tuple[list[PluginInfo], int]:
        """List plugins from the WordPress.org API.

        Returns:
            Tuple of (list of plugins, total pages)
        """
        async with httpx.AsyncClient(timeout=60) as client:
            try:
                params = {
                    "action": "query_plugins",
                    "request[page]": str(page),
                    "request[per_page]": str(per_page),
                    "request[browse]": browse,
                    "request[fields][last_updated]": "1",
                    "request[fields][active_installs]": "1",
                    "request[fields][downloaded]": "1",
                    "request[fields][download_link]": "1",
                    "request[fields][rating]": "1",
                    "request[fields][num_ratings]": "1",
                    "request[fields][tags]": "1",
                }
                response = await client.get(WP_API_BASE, params=params)
                response.raise_for_status()
                data = response.json()

                plugins = []
                for plugin_data in data.get("plugins", []):
                    if plugin_data.get("last_updated"):
                        try:
                            plugin_data["last_updated"] = datetime.fromisoformat(
                                plugin_data["last_updated"].replace(" ", "T")
                            )
                        except (ValueError, AttributeError):
                            plugin_data["last_updated"] = None

                    try:
                        plugins.append(PluginInfo(**plugin_data))
                    except Exception as e:
                        logger.warning(f"Failed to parse plugin: {e}")

                total_pages = data.get("info", {}).get("pages", 1)
                return plugins, total_pages

            except Exception as e:
                logger.error(f"Failed to list plugins (page {page}): {e}")
                return [], 0

    async def iter_all_plugins(
        self,
        filters: Optional[PluginFilters] = None,
        max_plugins: Optional[int] = None,
        randomize: bool = False,
        max_pages: int = 10,
    ) -> AsyncGenerator[PluginInfo, None]:
        """Iterate over plugins, optionally filtered and randomized.

        Args:
            filters: Plugin filters to apply (defaults to permissive defaults)
            max_plugins: Maximum number of plugins to yield
            randomize: If True, start from a random page and shuffle results
            max_pages: Maximum number of pages to check
        """
        if filters is None:
            filters = PluginFilters()

        min_last_updated = filters.min_last_updated_date
        yielded = 0
        skipped = 0

        if randomize:
            browse_types = ["updated", "popular", "new"]
            browse = random.choice(browse_types)
            _, total_pages = await self.list_plugins(page=1, browse=browse)
            if total_pages > 1:
                max_page = min(total_pages, 50)
                page = random.randint(1, max_page)
            else:
                page = 1
            logger.info(f"Randomized: browse={browse}, starting page={page}/{total_pages}")
        else:
            browse = "updated"
            page = 1

        pages_checked = 0

        while pages_checked < max_pages:
            plugins, total_pages = await self.list_plugins(
                page=page, browse=browse if randomize else "updated"
            )

            if not plugins:
                break

            if randomize:
                random.shuffle(plugins)

            for plugin in plugins:
                if not randomize and plugin.last_updated and plugin.last_updated < min_last_updated:
                    logger.info(f"Reached plugins older than {min_last_updated}, stopping")
                    logger.info(f"Total: yielded {yielded}, skipped {skipped}")
                    return

                if plugin_matches_filters(plugin, filters):
                    yield plugin
                    yielded += 1

                    if max_plugins and yielded >= max_plugins:
                        logger.info(f"Reached max plugins limit ({max_plugins})")
                        return
                else:
                    skipped += 1

            if page >= total_pages:
                break

            if randomize:
                page = random.randint(1, min(total_pages, 50))
            else:
                page += 1

            pages_checked += 1
            await asyncio.sleep(0.5)

        logger.info(f"Finished iterating plugins: yielded {yielded}, skipped {skipped}")

    async def download_plugin(self, plugin: PluginInfo) -> DownloadResult:
        """Download and extract a single plugin."""
        async with self._semaphore:
            start_time = time.time()
            slug = plugin.slug
            version = plugin.version

            plugin_dir = self.plugins_dir / slug / version
            if plugin_dir.exists() and any(plugin_dir.iterdir()):
                logger.debug(f"Plugin {slug} v{version} already downloaded")
                return DownloadResult(
                    slug=slug,
                    version=version,
                    success=True,
                    local_path=str(plugin_dir),
                )

            download_url = plugin.download_link
            if not download_url:
                download_url = f"{WP_DOWNLOAD_BASE}{slug}.{version}.zip"

            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout,
                    follow_redirects=True,
                ) as client:
                    response = await client.get(download_url)
                    response.raise_for_status()

                    content = response.content
                    file_size = len(content)

                    plugin_dir.mkdir(parents=True, exist_ok=True)
                    zip_path = plugin_dir.parent / f"{version}.zip"
                    zip_path.write_bytes(content)

                    try:
                        with zipfile.ZipFile(zip_path, "r") as zf:
                            zf.extractall(plugin_dir)
                    finally:
                        zip_path.unlink(missing_ok=True)

                    elapsed = time.time() - start_time
                    logger.info(
                        f"Downloaded {slug} v{version} ({file_size / 1024:.1f} KB) in {elapsed:.1f}s"
                    )

                    return DownloadResult(
                        slug=slug,
                        version=version,
                        success=True,
                        local_path=str(plugin_dir),
                        download_time_seconds=elapsed,
                        file_size_bytes=file_size,
                    )

            except Exception as e:
                logger.error(f"Failed to download {slug}: {e}")
                return DownloadResult(
                    slug=slug,
                    version=version,
                    success=False,
                    error=str(e),
                    download_time_seconds=time.time() - start_time,
                )

    async def download_plugins(self, plugins: list[PluginInfo]) -> list[DownloadResult]:
        """Download multiple plugins concurrently."""
        tasks = [self.download_plugin(plugin) for plugin in plugins]
        return await asyncio.gather(*tasks)

    def get_plugin_path(self, slug: str, version: str) -> Optional[Path]:
        """Get the local path for a downloaded plugin."""
        plugin_dir = self.plugins_dir / slug / version
        if plugin_dir.exists():
            return plugin_dir
        return None

    def cleanup_old_versions(self, slug: str, keep_versions: int = 2) -> int:
        """Remove old versions of a plugin, keeping the N most recent."""
        plugin_base = self.plugins_dir / slug
        if not plugin_base.exists():
            return 0

        versions = sorted(plugin_base.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)

        removed = 0
        for version_dir in versions[keep_versions:]:
            if version_dir.is_dir():
                shutil.rmtree(version_dir)
                removed += 1

        return removed
