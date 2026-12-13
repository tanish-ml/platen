"""Native ``AnimatedHtmlClip`` bridging Timeline time & beats to ``HtmlBlock`` CSS variables."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from PIL import Image

from openstudio.canvas.browser_pool import BrowserPool
from openstudio.canvas.html_block import HtmlBlock
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache
from openstudio.styles.core import Style

CssVarsCallback = Callable[[float, float, float], Mapping[str, str | float | int]]


@dataclass(slots=True)
class AnimatedHtmlClip:
    """Animate HTML/CSS markup across a ``Timeline`` via per-frame CSS custom properties.

    Automatically injects ``--time``, ``--progress`` (``0.0..1.0``), and
    ``--beat-pulse`` (``0.0..1.0`` decaying smoothly after each timestamp in
    ``beat_times``), plus any custom variables returned by ``css_vars_fn(t, progress, beat)``.
    Supports optional ``quantize_steps`` frame-bucket caching via ``GLOBAL_RENDER_CACHE``
    so 30-60fps kinetic typography renders rapidly without writing custom ``render_at`` wrappers.

    Parameters
    ----------
    markup : str
        HTML/CSS fragment rendered via sandboxed offline ``HtmlBlock``.
    duration : float, default=3.0
        Clip duration in seconds used to normalize ``--progress`` in ``[0.0, 1.0]``.
    style : Style or str or None, default=None
        Optional ``Style`` preset injected as ``--os-*`` CSS custom properties.
    css_vars_fn : Callable[[float, float, float], Mapping[str, str | float | int]] or None
        Optional callback ``(t, progress, beat_pulse) -> dict[str, value]`` computing
        additional CSS variables per frame.
    beat_times : Sequence[float], default=()
        Optional audio beat timestamps (seconds) from :func:`detect_beats` driving
        ``--beat-pulse``.
    beat_decay : float, default=0.18
        Exponential decay time constant (seconds) for ``--beat-pulse`` after each beat.
    quantize_steps : int or None, default=None
        When set (e.g. ``16`` or ``24``), quantizes ``progress`` and ``beat_pulse`` into
        discrete buckets to maximize ``RenderCache`` hits across consecutive frames.
    audit_dom : bool, default=False
        Whether to run the DOM bounding-box auditor on every frame (disabled by default
        so off-screen kinetic entrances do not trip ``OS-E001``).
    use_cache : bool, default=True
        Memoize rendered frames in ``GLOBAL_RENDER_CACHE`` keyed by markup + CSS variables.

    Examples
    --------
    >>> clip = AnimatedHtmlClip(
    ...     "<div style='opacity: var(--progress)'>Hello</div>",
    ...     duration=2.0,
    ...     quantize_steps=10,
    ... )
    >>> clip.css_vars_at(1.0)["--progress"]
    '0.500'
    """

    markup: str
    duration: float = 3.0
    style: Style | str | None = None
    css_vars_fn: CssVarsCallback | None = None
    beat_times: Sequence[float] = ()
    beat_decay: float = 0.18
    quantize_steps: int | None = None
    audit_dom: bool = False
    use_cache: bool = True
    _last_render_backend: str = field(default="unrendered", init=False, repr=False)

    def beat_pulse_at(self, local_t: float) -> float:
        """Compute the smooth decaying ``[0.0, 1.0]`` beat pulse at ``local_t``."""
        if not self.beat_times:
            return 0.0
        decay = max(1e-3, float(self.beat_decay))
        best = 0.0
        for bt in self.beat_times:
            dt = local_t - float(bt)
            if dt >= 0.0:
                val = math.exp(-dt / decay)
                if val > best:
                    best = val
        return max(0.0, min(1.0, best))

    def css_vars_at(self, local_t: float) -> dict[str, str]:
        """Compute the normalized ``:root`` CSS variable mapping for ``local_t``."""
        dur = max(1e-6, float(self.duration))
        clamped_t = max(0.0, min(dur, float(local_t)))
        progress = clamped_t / dur
        if self.quantize_steps is not None and self.quantize_steps > 0:
            steps = float(self.quantize_steps)
            progress = round(progress * steps) / steps
            clamped_t = progress * dur
            beat = round(self.beat_pulse_at(clamped_t) * steps) / steps
        else:
            beat = self.beat_pulse_at(clamped_t)

        out: dict[str, str] = {
            "--time": f"{clamped_t:.3f}",
            "--progress": f"{progress:.3f}",
            "--beat-pulse": f"{beat:.3f}",
        }
        if self.css_vars_fn is not None:
            extra = self.css_vars_fn(clamped_t, progress, beat)
            for key, val in extra.items():
                css_key = key if key.startswith("--") else f"--{key}"
                if isinstance(val, float):
                    out[css_key] = f"{val:.4f}"
                else:
                    out[css_key] = str(val)
        return out

    def render_at(
        self,
        local_t: float,
        width: int,
        height: int,
        *,
        pool: BrowserPool | None = None,
        cache: RenderCache | None = GLOBAL_RENDER_CACHE,
    ) -> Image.Image:
        """Render the HTML/CSS frame for clip-local timestamp ``local_t``."""
        css_vars = self.css_vars_at(local_t)
        block = HtmlBlock(
            markup=self.markup,
            width=max(1, int(width)),
            height=max(1, int(height)),
            style=self.style,
            css_vars=css_vars,
            audit_dom=self.audit_dom,
            use_cache=self.use_cache,
        )
        img = block.render_image(pool=pool, cache=cache)
        self._last_render_backend = block.last_render_backend
        return img


__all__ = ["AnimatedHtmlClip", "CssVarsCallback"]
