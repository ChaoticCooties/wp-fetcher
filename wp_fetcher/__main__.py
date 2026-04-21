"""CLI entrypoint: python -m wp_fetcher"""

import asyncio
import argparse
import json
import logging
import sys

from .client import WordPressPluginClient
from .models import PluginFilters


def main():
    parser = argparse.ArgumentParser(
        prog="wp-fetcher",
        description="Fetch and download WordPress plugins from wordpress.org",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- fetch command ---
    fetch_parser = subparsers.add_parser("fetch", help="Download plugins")
    fetch_parser.add_argument("--slug", help="Download a specific plugin by slug")
    fetch_parser.add_argument("--count", type=int, default=10, help="Number of plugins to fetch (default: 10)")
    fetch_parser.add_argument("--randomize", action="store_true", help="Randomize plugin selection")
    fetch_parser.add_argument("--output", "-o", default="./plugins", help="Output directory (default: ./plugins)")
    fetch_parser.add_argument("--concurrency", type=int, default=10, help="Concurrent downloads (default: 10)")
    fetch_parser.add_argument("--min-installs", type=int, default=1000, help="Minimum active installs (default: 1000)")
    fetch_parser.add_argument("--min-updated", default="2023-01-01", help="Minimum last updated date (default: 2023-01-01)")
    fetch_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose logging")

    # --- info command ---
    info_parser = subparsers.add_parser("info", help="Get plugin information")
    info_parser.add_argument("slug", help="Plugin slug")
    info_parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # --- list command ---
    list_parser = subparsers.add_parser("list", help="List plugins from the API")
    list_parser.add_argument("--browse", choices=["updated", "popular", "new"], default="updated")
    list_parser.add_argument("--page", type=int, default=1)
    list_parser.add_argument("--count", type=int, default=20, help="Number of plugins to show")
    list_parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    args = parser.parse_args()

    level = logging.DEBUG if getattr(args, "verbose", False) else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.command == "fetch":
        asyncio.run(_fetch(args))
    elif args.command == "info":
        asyncio.run(_info(args))
    elif args.command == "list":
        asyncio.run(_list(args))


async def _fetch(args):
    client = WordPressPluginClient(
        plugins_dir=args.output,
        concurrency=args.concurrency,
    )

    if args.slug:
        plugin = await client.get_plugin_info(args.slug)
        if not plugin:
            print(f"Plugin '{args.slug}' not found")
            sys.exit(1)
        result = await client.download_plugin(plugin)
        if result.success:
            print(f"Downloaded {result.slug} v{result.version} -> {result.local_path}")
        else:
            print(f"Failed: {result.error}")
            sys.exit(1)
        return

    filters = PluginFilters(
        min_active_installs=args.min_installs,
        min_last_updated=args.min_updated,
    )

    plugins = []
    async for plugin in client.iter_all_plugins(
        filters=filters,
        max_plugins=args.count,
        randomize=args.randomize,
    ):
        plugins.append(plugin)

    if not plugins:
        print("No plugins matched filters")
        return

    print(f"Downloading {len(plugins)} plugins...")
    results = await client.download_plugins(plugins)

    succeeded = sum(1 for r in results if r.success)
    failed = sum(1 for r in results if not r.success)
    total_bytes = sum(r.file_size_bytes for r in results if r.success)

    print(f"Done: {succeeded} downloaded, {failed} failed, {total_bytes / 1024 / 1024:.1f} MB total")


async def _info(args):
    client = WordPressPluginClient()
    plugin = await client.get_plugin_info(args.slug)

    if not plugin:
        print(f"Plugin '{args.slug}' not found")
        sys.exit(1)

    if args.as_json:
        print(plugin.model_dump_json(indent=2))
    else:
        print(f"{plugin.name} ({plugin.slug})")
        print(f"  Version:    {plugin.version}")
        print(f"  Author:     {plugin.author}")
        print(f"  Installs:   {plugin.active_installs:,}" if plugin.active_installs else "  Installs:   unknown")
        print(f"  Downloads:  {plugin.downloaded:,}" if plugin.downloaded else "  Downloads:  unknown")
        print(f"  Rating:     {plugin.rating}/100 ({plugin.num_ratings} ratings)" if plugin.rating else "  Rating:     unrated")
        print(f"  Updated:    {plugin.last_updated.date()}" if plugin.last_updated else "  Updated:    unknown")
        print(f"  Requires:   WP {plugin.requires}, PHP {plugin.requires_php}")
        if plugin.tags:
            print(f"  Tags:       {', '.join(plugin.tags.values())}")


async def _list(args):
    client = WordPressPluginClient()
    plugins, total_pages = await client.list_plugins(page=args.page, browse=args.browse)

    plugins = plugins[: args.count]

    if args.as_json:
        print(json.dumps([p.model_dump(mode="json") for p in plugins], indent=2, default=str))
    else:
        print(f"Page {args.page}/{total_pages} ({args.browse})\n")
        for p in plugins:
            installs = f"{p.active_installs:>10,}" if p.active_installs else "         ?"
            print(f"  {installs} installs  {p.slug} ({p.version})")


if __name__ == "__main__":
    main()
