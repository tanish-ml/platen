"""Turn-1 performance budget instrumentation, browser pre-warming, and CSS memoization."""

from __future__ import annotations

import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from PIL import Image

from platen.canvas.browser_pool import GLOBAL_BROWSER_POOL, BrowserPool
from platen.canvas.html_block import HtmlBlock
from platen.core.cache import GLOBAL_RENDER_CACHE, RenderCache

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
        '<div><pl-icon name="zap" size="22" />'
        '<div class="text-xl font-heading text-primary">Turn-1 Perf Probe</div></div>'
        '<pl-boolean op="subtract" shapes="crescent" width="84" height="84" />'
        '<pl-shader kind="grain" opacity="0.18" blend="multiply" />'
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

    from platen.canvas.backend import TakumiBackend, resolve_backend, takumi_available

    measure_ms = 0.0
    if takumi_available():
        t_m = time.perf_counter()
        TakumiBackend().measure(block.build_document(), block.width, block.height)
        measure_ms = (time.perf_counter() - t_m) * 1000.0

    # Measure true warm paint (bypassing RenderCache via a distinct text mutation).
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

    resolved_active = resolve_backend("auto", pool=active)
    return {
        "takumi_ready": takumi_available(),
        "active_backend": resolved_active.name,
        "measure_ms": round(measure_ms, 2),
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


@dataclass(frozen=True, slots=True)
class BatchItemResult:
    """Per-item render and audit telemetry emitted by :func:`render_batch`."""

    label: str
    output_path: Path
    render_ms: float
    error_count: int = 0
    warning_count: int = 0
    warnings: tuple[dict[str, Any], ...] = ()
    fix_log: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize this item result into a JSON-compatible dictionary."""
        return {
            "label": self.label,
            "output_path": str(self.output_path),
            "render_ms": round(self.render_ms, 2),
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "warnings": list(self.warnings),
            "fix_log": self.fix_log,
        }


@dataclass(frozen=True, slots=True)
class BatchRenderReport:
    """Aggregate report returned by :func:`render_batch`."""

    items: tuple[BatchItemResult, ...]
    total_ms: float
    contact_sheet_path: Path | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this batch report into a JSON-compatible dictionary."""
        return {
            "item_count": len(self.items),
            "total_ms": round(self.total_ms, 2),
            "contact_sheet_path": str(self.contact_sheet_path) if self.contact_sheet_path else None,
            "items": [it.to_dict() for it in self.items],
            "metadata": dict(self.metadata),
        }


def render_batch(
    items: Mapping[str, Any] | Sequence[tuple[str, Any]],
    *,
    out_dir: str | Path,
    auto_fix: bool = False,
    prefix_index: bool = False,
    backend: Literal["auto", "takumi", "chromium"] | None = None,
    contact_sheet_path: str | Path | None = None,
    columns: int = 2,
    thumb_width: int = 540,
    pool: BrowserPool | None = None,
) -> BatchRenderReport:
    """Render multiple Canvases, Scenes, or HtmlBlocks in one warm ``BrowserPool`` lifecycle.

    Guarantees strict cross-canvas cache isolation even when every item reuses identical
    layer IDs (such as ``id="main_html"``), supports optional per-item ``auto_fix()``,
    and optionally tiles all outputs into a labeled contact sheet PNG.
    """
    from platen.compiler import (
        SpatialAST,
        analyze_spatial_ast,
        auto_fix_html_block,
        lint_spatial_ast,
    )
    from platen.qa import render_contact_sheet

    active_pool = pool if pool is not None else GLOBAL_BROWSER_POOL
    dest_dir = Path(out_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    pairs = list(items.items()) if isinstance(items, Mapping) else list(items)

    t_batch = time.perf_counter()
    results: list[BatchItemResult] = []
    rendered_imgs: list[Image.Image] = []
    labels: list[str] = []
    used_stems: set[str] = set()

    for idx, (label, item) in enumerate(pairs):
        t0 = time.perf_counter()
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", label.strip()).strip("_") or f"item_{idx + 1}"
        has_num_prefix = bool(re.match(r"^\d+[_-]", safe_stem))
        stem = f"{idx + 1:02d}_{safe_stem}" if (prefix_index and not has_num_prefix) else safe_stem
        if stem in used_stems:
            stem = f"{stem}_{idx + 1:02d}"
        used_stems.add(stem)
        out_path = dest_dir / f"{stem}.png"
        fix_dict: dict[str, Any] | None = None
        err_count = 0
        warn_dicts: list[dict[str, Any]] = []

        if isinstance(item, HtmlBlock):
            blk = item
            if auto_fix:
                blk, fl = auto_fix_html_block(blk, max_passes=3)
                fix_dict = fl.to_dict()
                err_count = len(fl.remaining_errors)
                warn_dicts = [w.to_dict() for w in fl.warnings]
            else:
                ast = SpatialAST.from_html_block(blk)
                err_count = len(analyze_spatial_ast(ast))
                warn_dicts = [w.to_dict() for w in lint_spatial_ast(ast, style_name=ast.style_name)]
            img = blk.render_image(pool=active_pool, backend=backend)
            img.save(out_path, format="PNG")
        else:
            canvas_obj = (
                item.render_canvas()
                if hasattr(item, "render_canvas") and callable(item.render_canvas)
                else item
            )
            if hasattr(canvas_obj, "_materialize_html_blocks") and callable(
                canvas_obj._materialize_html_blocks
            ):
                canvas_obj._materialize_html_blocks(pool=active_pool, backend=backend)
            if auto_fix and hasattr(canvas_obj, "auto_fix") and callable(canvas_obj.auto_fix):
                fl = canvas_obj.auto_fix(max_passes=3)
                fix_dict = fl.to_dict()
                err_count = len(fl.remaining_errors)
                warn_dicts = [w.to_dict() for w in fl.warnings]
            elif hasattr(canvas_obj, "layers"):
                ast = SpatialAST.from_canvas(canvas_obj)
                err_count = len(analyze_spatial_ast(ast))
                warn_dicts = [w.to_dict() for w in lint_spatial_ast(ast)]
            img = canvas_obj.render_image()
            img.save(out_path, format="PNG")

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        GLOBAL_TELEMETRY.record(
            render_ms=elapsed_ms if not isinstance(item, HtmlBlock) else 0.0,
            os_errors=err_count if not auto_fix else 0,
        )
        results.append(
            BatchItemResult(
                label=label,
                output_path=out_path.resolve(),
                render_ms=elapsed_ms,
                error_count=err_count,
                warning_count=len(warn_dicts),
                warnings=tuple(warn_dicts),
                fix_log=fix_dict,
            )
        )
        rendered_imgs.append(img.convert("RGBA"))
        labels.append(label)

    sheet_out: Path | None = None
    if contact_sheet_path is not None and rendered_imgs:
        sheet_p = Path(contact_sheet_path)
        sheet_p.parent.mkdir(parents=True, exist_ok=True)
        render_contact_sheet(
            rendered_imgs,
            output_path=sheet_p,
            columns=columns,
            thumb_width=thumb_width,
            labels=labels,
        )
        sheet_out = sheet_p.resolve()

    from platen.canvas.backend import resolve_backend, takumi_available

    resolved_batch_backend = resolve_backend(backend or "auto", pool=active_pool).name
    return BatchRenderReport(
        items=tuple(results),
        total_ms=(time.perf_counter() - t_batch) * 1000.0,
        contact_sheet_path=sheet_out,
        metadata={
            "active_backend": resolved_batch_backend,
            "takumi_ready": takumi_available(),
        },
    )


@dataclass(slots=True)
class SessionTelemetry:
    """Lightweight local friction & ergonomics telemetry tracker for agent sessions."""

    tool_calls: int = 0
    render_ms_total: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0
    autofix_repairs: int = 0
    unknown_icon_warnings: int = 0
    os_errors: int = 0

    def record(
        self,
        *,
        render_ms: float = 0.0,
        cache_hits: int = 0,
        cache_misses: int = 0,
        autofix_repairs: int = 0,
        unknown_icon_warnings: int = 0,
        os_errors: int = 0,
    ) -> None:
        """Record metrics from a single tool call or SDK render/audit pass."""
        self.tool_calls += 1
        self.render_ms_total += max(0.0, float(render_ms))
        self.cache_hits += max(0, int(cache_hits))
        self.cache_misses += max(0, int(cache_misses))
        self.autofix_repairs += max(0, int(autofix_repairs))
        self.unknown_icon_warnings += max(0, int(unknown_icon_warnings))
        self.os_errors += max(0, int(os_errors))

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable telemetry snapshot including global cache hit ratio."""
        cstats = GLOBAL_RENDER_CACHE.stats()
        hits = max(self.cache_hits, int(cstats.get("hits", 0)))
        misses = max(self.cache_misses, int(cstats.get("misses", 0)))
        total = hits + misses
        ratio = round(hits / total, 4) if total > 0 else 0.0
        return {
            "tool_calls": self.tool_calls,
            "render_ms": round(self.render_ms_total, 2),
            "render_ms_total": round(self.render_ms_total, 2),
            "cache_hits": hits,
            "cache_misses": misses,
            "cache_hit_ratio": ratio,
            "autofix_repairs": self.autofix_repairs,
            "unknown_icon_warnings": self.unknown_icon_warnings,
            "os_errors": self.os_errors,
        }


GLOBAL_TELEMETRY: SessionTelemetry = SessionTelemetry()


def telemetry_summary() -> dict[str, Any]:
    """Return a JSON-serializable snapshot of ``GLOBAL_TELEMETRY``."""
    return GLOBAL_TELEMETRY.snapshot()


__all__ = [
    "GLOBAL_TELEMETRY",
    "TURN1_WARM_BUDGET_MS",
    "BatchItemResult",
    "BatchRenderReport",
    "SessionTelemetry",
    "benchmark_turn1_render",
    "prewarm_browser_pool",
    "render_batch",
    "telemetry_summary",
]
