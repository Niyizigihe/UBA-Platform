from __future__ import annotations

import logging
import time

from elasticsearch import AsyncElasticsearch

logger = logging.getLogger("uba.es")
_INDEX_CACHE: dict[str, tuple[float, str]] = {}


async def healthy_index_pattern(es: AsyncElasticsearch, pattern: str) -> str:
    """Return a comma-separated list of non-red indices matching the pattern.

    A red index in a wildcard pattern can make Elasticsearch return partial search
    results without aggregations. Aggregation endpoints should avoid those shards.
    """
    cached = _INDEX_CACHE.get(pattern)
    if cached and (time.time() - cached[0]) < 30:
        return cached[1]
    try:
        rows = await es.cat.indices(index=pattern, format="json")
    except Exception as exc:
        logger.warning("[ES] Could not resolve healthy indices for %s: %s", pattern, exc)
        return pattern
    indices = [
        row.get("index")
        for row in rows.body
        if row.get("index") and row.get("status") == "open" and row.get("health") != "red"
    ]
    if not indices:
        return pattern
    if len(indices) != len(rows.body):
        skipped = [row.get("index") for row in rows.body if row.get("health") == "red"]
        logger.warning("[ES] Skipping red indices for aggregation search: %s", skipped)
    resolved = ",".join(indices)
    _INDEX_CACHE[pattern] = (time.time(), resolved)
    return resolved
