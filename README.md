# wp-fetcher

Async WordPress plugin fetcher for security research. Downloads plugins from wordpress.org with configurable filtering and randomized crawling.

Extracted from [Project Umbra](https://cooties.me/blog/project-umbra), an LLM-powered supply chain vulnerability scanner.

## Install

```bash
pip install .
```

Or for development:

```bash
pip install -e .
```

## Usage

### CLI

```bash
# Download 10 random plugins with at least 1000 installs
wp-fetcher fetch --randomize --count 10

# Download a specific plugin
wp-fetcher fetch --slug contact-form-7

# Download 50 plugins updated since 2024, minimum 5000 installs
wp-fetcher fetch --count 50 --min-installs 5000 --min-updated 2024-01-01 -o ./data/plugins

# Get info about a plugin
wp-fetcher info contact-form-7
wp-fetcher info contact-form-7 --json

# List plugins from the API
wp-fetcher list --browse popular --count 20
wp-fetcher list --browse new --json
```

### Python

```python
import asyncio
from wp_fetcher import WordPressPluginClient, PluginFilters

async def main():
    client = WordPressPluginClient(plugins_dir="./plugins")

    # Fetch a specific plugin
    plugin = await client.get_plugin_info("contact-form-7")
    result = await client.download_plugin(plugin)
    print(result.local_path)

    # Iterate with filters
    filters = PluginFilters(
        min_active_installs=5000,
        min_last_updated="2024-01-01",
        exclude_tags=["woocommerce"],
    )

    plugins = []
    async for plugin in client.iter_all_plugins(
        filters=filters,
        max_plugins=20,
        randomize=True,
    ):
        plugins.append(plugin)

    # Download concurrently (default 10 at a time)
    results = await client.download_plugins(plugins)
    for r in results:
        if r.success:
            print(f"{r.slug} v{r.version} -> {r.local_path}")

asyncio.run(main())
```

## Filtering

`PluginFilters` supports:

| Field | Default | Description |
|-------|---------|-------------|
| `min_active_installs` | 1000 | Minimum active install count |
| `max_active_installs` | None | Maximum active install count |
| `min_last_updated` | 2023-01-01 | Oldest allowed update date |
| `min_downloads` | 0 | Minimum total downloads |
| `min_rating` | 0 | Minimum rating (0-100) |
| `min_num_ratings` | 0 | Minimum number of ratings |
| `include_tags` | [] | Only include plugins with these tags |
| `exclude_tags` | [] | Exclude plugins with these tags |
| `include_slugs` | [] | Always include these slugs |
| `exclude_slugs` | [] | Always exclude these slugs |

## Randomized Crawling

With `randomize=True`, the client:

1. Picks a random browse order (updated, popular, or new)
2. Selects a random starting page (capped at page 50)
3. Shuffles results within each page

This provides broad coverage across the ecosystem rather than always scanning the same most-recently-updated plugins.

## License

MIT
