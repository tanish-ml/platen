"""Turn-1 performance budget instrumentation, browser pre-warming, and CSS memoization."""

from __future__ import annotations

import time
from typing import Any

from openstudio.canvas.browser_pool import GLOBAL_BROWSER_POOL, BrowserPool
from openstudio.canvas.html_block import HtmlBlock
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache

TURN1_WARM_BUDGET_MS: float = 1500.0


def prewarm_browser_pool(pool: BrowserPool | None = None) -> float:
    """Lazily warm up ``BrowserPool`` with a minimal transparent ``HtmlBlock`` render.

    Parameters
    ----------
    pool : BrowserPool or None, default=None
        Browser pool instance to warm; defaults to ``GLOBAL_BROWSER_POOL``.

    Returns
    -------
    float
        Elapsed warmup duration in milliseconds.
    """
    active = pool if pool is not None else GLOBAL_BROWSER_POOL
    t0 = time.perf_counter()
    block = HtmlBlock(
        markup='<div class="w-full h-full flex items-center justify-center">OK</div>',
        width=64,
        height=32,
        style="MidnightPro",
        audit_dom=False,
        use_cache=False,
    )
    block.render_image(pool=active, cache=None)
    return round((time.perf_counter() - t0) * 1000.0, 2)


def benchmark_turn1_render(
    *,
    pool: BrowserPool | None = None,
    budget_ms: float = TURN1_WARM_BUDGET_MS,
) -> dict[str, Any]:
    """Measure cold vs. warm Turn-1 ``HtmlBlock`` + ``<os-*>`` render & audit latency.

    Returns
    -------
    dict[str, Any]
        Dictionary containing ``cold_ms``, ``warm_ms``, ``budget_ms``,
        ``within_1500ms_budget``, ``backend``, and ``cache_hits``.
    """
    active = pool if pool is not None else GLOBAL_BROWSER_POOL
    bench_cache = RenderCache(max_entries=64)
    markup = (
        '<div class="relative w-full h-full overflow-hidden p-6 rounded-2xl bg-surface '
        'flex items-center justify-between">'
        '<div><os-icon name="zap" size="22" />'
        '<div class="text-xl font-heading text-primary">Turn-1 Perf Probe</div></div>'
        '<os-boolean op="subtract" shapes="crescent" width="84" height="84" />'
        '<os-shader kind="grain" opacity="0.18" blend="multiply" />'
        "</div>"
    )
    block = HtmlBlock(
        markup=markup,
        width=640,
        height=240,
        style="MidnightPro",
        audit_dom=True,
        use_cache=True,
    )

    t0 = time.perf_counter()
    block.render_image(pool=active, cache=bench_cache)
    cold_ms = (time.perf_counter() - t0) * 1000.0

    # Measure true warm Chromium paint (bypassing RenderCache via a distinct text mutation).
    uncached_block = HtmlBlock(
        markup=markup.replace("Turn-1 Perf Probe", "Turn-1 Perf Probe (Warm)"),
        width=640,
        height=240,
        style="MidnightPro",
        audit_dom=True,
        use_cache=True,
    )
    t_uncached = time.perf_counter()
    uncached_block.render_image(pool=active, cache=bench_cache)
    uncached_warm_ms = (time.perf_counter() - t_uncached) * 1000.0

    # Measure warm RenderCache hit path.
    t1 = time.perf_counter()
    block.render_image(pool=active, cache=bench_cache)
    cached_warm_ms = (time.perf_counter() - t1) * 1000.0

    return {
        "cold_ms": round(cold_ms, 2),
        "uncached_warm_ms": round(uncached_warm_ms, 2),
        "cached_warm_ms": round(cached_warm_ms, 2),
        "warm_ms": round(cached_warm_ms, 2),
        "budget_ms": round(float(budget_ms), 2),
        "within_1500ms_budget": cached_warm_ms < float(budget_ms),
        "uncached_within_1500ms": uncached_warm_ms < float(budget_ms),
        "backend": block.last_render_backend,
        "cache_hits": bench_cache.stats()["hits"],
        "global_cache_entries": GLOBAL_RENDER_CACHE.stats().get("entries", 0),
    }


__all__ = [
    "TURN1_WARM_BUDGET_MS",
    "benchmark_turn1_render",
    "prewarm_browser_pool",
]
