"""First-class ``ManimClip`` bridge with ``Style.to_manim_theme()``, cache, and offline fallback."""

from __future__ import annotations

import math
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.probe import probe_manim
from openstudio.styles.core import Style


@dataclass(slots=True)
class ManimClip:
    """Embed a ``manim.Scene`` mathematical animation as a transparent RGBA ``Timeline`` clip.

    Probes host ``manim`` (or ``openstudio[manim]``) and injects active ``Style`` tokens via
    ``style.to_manim_theme()``. When ``manim`` is not installed, synthesizes a deterministic
    transparent-background parametric vector animation so offline/CI timelines never break.

    Parameters
    ----------
    scene_code : str
        Python source defining a ``manim.Scene`` subclass (or mathematical description).
    scene_class : str, default="OpenStudioScene"
        Name of the ``Scene`` class inside ``scene_code``.
    duration : float, default=2.0
        Clip duration in seconds.
    fps : int, default=24
        Target frame rate matching the host ``Timeline``.
    width : int, default=1280
        Frame width in pixels.
    height : int, default=720
        Frame height in pixels.
    style : Style or str or None, default=None
        Optional ``Style`` whose palette and font triad are injected via ``to_manim_theme()``.
    title : str or None, default=None
        Optional caption/label rendered in the deterministic offline fallback.
    use_cache : bool, default=True
        Memoize rendered frame sequences in ``GLOBAL_RENDER_CACHE``.
    """

    scene_code: str
    scene_class: str = "OpenStudioScene"
    duration: float = 2.0
    fps: int = 24
    width: int = 1280
    height: int = 720
    style: Style | str | None = None
    title: str | None = None
    use_cache: bool = True
    last_render_backend: str = field(default="unrendered", init=False)
    cache_hits: int = field(default=0, init=False)

    def _resolved_style(self) -> Style:
        if isinstance(self.style, Style):
            return self.style
        if isinstance(self.style, str):
            return Style.get(self.style)
        return Style.get("MidnightPro")

    def build_themed_script(self) -> str:
        """Prepend ``Style.to_manim_theme()`` constants ahead of ``scene_code``."""
        st = self._resolved_style()
        theme = st.to_manim_theme()
        header = (
            "# Auto-injected OpenStudio Style theme\n"
            f"OS_THEME = {theme!r}\n"
            f"OS_BG = {theme.get('background_color', st.palette.bg_primary)!r}\n"
            f"OS_ACCENT = {theme.get('accent_color', st.palette.accent_bright)!r}\n"
            f"OS_TEXT = {theme.get('text_color', st.palette.text_primary)!r}\n"
            f"OS_FONT = {theme.get('font_heading', 'Inter')!r}\n\n"
        )
        return header + self.scene_code

    def _render_via_host_manim(self, width: int, height: int) -> list[Image.Image] | None:
        """Render transparent alpha RGBA PNG sequence via host ``manim`` CLI when available."""
        status = probe_manim()
        if not status.available or not status.path:
            return None
        try:
            with tempfile.TemporaryDirectory(prefix="os_manim_") as tmpdir:
                script_path = Path(tmpdir) / "scene.py"
                media_dir = Path(tmpdir) / "media"
                script_path.write_text(self.build_themed_script(), encoding="utf-8")
                cmd = [
                    status.path,
                    "render",
                    "-t",
                    "--format=png",
                    "--fps",
                    str(max(1, int(self.fps))),
                    "-r",
                    f"{width},{height}",
                    "--media_dir",
                    str(media_dir),
                    str(script_path),
                    self.scene_class,
                ]
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=30.0,
                    check=False,
                )
                if proc.returncode != 0:
                    return None
                pngs = sorted(media_dir.rglob("*.png"))
                if not pngs:
                    return None
                frames: list[Image.Image] = []
                for p in pngs:
                    with Image.open(p) as im:
                        frames.append(im.convert("RGBA").resize((width, height)))
                return frames
        except Exception:  # noqa: BLE001
            return None

    def _render_fallback_frame(
        self,
        progress: float,
        width: int,
        height: int,
    ) -> Image.Image:
        """Synthesize a deterministic transparent-background mathematical curve frame."""
        st = self._resolved_style()
        p = max(0.0, min(1.0, progress))
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        accent = parse_hex_color(st.palette.accent_bright)
        text_col = parse_hex_color(st.palette.text_primary)
        axis_col = parse_hex_color(st.palette.border_subtle)

        cx, cy = width / 2.0, height / 2.0
        span_x = width * 0.36
        span_y = height * 0.28

        # Draw coordinate axes with smooth fade-in.
        draw.line([(cx - span_x, cy), (cx + span_x, cy)], fill=axis_col, width=2)
        draw.line([(cx, cy - span_y), (cx, cy + span_y)], fill=axis_col, width=2)

        # Progressive Lissajous / harmonic curve drawn from t=0..progress.
        n_total = 120
        n_draw = max(2, int(round(p * n_total)))
        pts: list[tuple[float, float]] = []
        for i in range(n_draw):
            u = (i / float(n_total - 1)) * 2.0 * math.pi
            px = cx + span_x * 0.85 * math.sin(2.0 * u + p * 0.5)
            py = cy - span_y * 0.80 * math.sin(3.0 * u)
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=accent, width=4)
        # Moving tracer dot at curve tip.
        tip_x, tip_y = pts[-1]
        draw.ellipse(
            [(tip_x - 7, tip_y - 7), (tip_x + 7, tip_y + 7)], fill=text_col, outline=accent, width=2
        )

        label = self.title or self.scene_class
        font = FontRegistry.get_pil_font("mono", FontStyle.BOLD, max(16, width // 54))
        draw.text((int(cx - span_x), int(cy - span_y - 38)), label, font=font, fill=text_col)
        return img

    def render_sequence(
        self,
        *,
        width: int | None = None,
        height: int | None = None,
        cache: RenderCache | None = GLOBAL_RENDER_CACHE,
    ) -> list[Image.Image]:
        """Render or retrieve from ``RenderCache`` the full RGBA frame sequence."""
        w = int(width if width is not None else self.width)
        h = int(height if height is not None else self.height)
        st = self._resolved_style()
        n_frames = max(1, int(round(self.duration * self.fps)))

        cache_key: str | None = None
        if self.use_cache and cache is not None:
            cache_key = compute_content_key(
                {
                    "kind": "manim_clip",
                    "scene_code": self.scene_code,
                    "scene_class": self.scene_class,
                    "style_hash": st.style_hash(),
                    "width": w,
                    "height": h,
                    "fps": self.fps,
                    "duration": self.duration,
                    "title": self.title,
                }
            )
            cached = cache.get(cache_key)
            if isinstance(cached, tuple) and len(cached) == 2 and isinstance(cached[0], list):
                self.cache_hits += 1
                self.last_render_backend = str(cached[1])
                return [im.copy() for im in cached[0]]

        host_frames = self._render_via_host_manim(w, h)
        if host_frames is not None:
            frames = host_frames
            backend = "manim"
        else:
            frames = [
                self._render_fallback_frame(i / float(max(1, n_frames - 1)), w, h)
                for i in range(n_frames)
            ]
            backend = "fallback"

        self.last_render_backend = backend
        if self.use_cache and cache is not None and cache_key is not None:
            cache.put(cache_key, (frames, backend))
        return [im.copy() for im in frames]

    def render_at(
        self,
        local_t: float,
        width: int,
        height: int,
    ) -> Image.Image:
        """Implement ``TimeRenderable`` so ``ManimClip`` mounts directly onto a ``Timeline``."""
        frames = self.render_sequence(width=width, height=height)
        if not frames:
            return Image.new("RGBA", (width, height), (0, 0, 0, 0))
        progress = 0.0 if self.duration <= 0.0 else max(0.0, min(1.0, local_t / self.duration))
        idx = min(len(frames) - 1, int(round(progress * (len(frames) - 1))))
        return frames[idx]


__all__ = ["ManimClip"]
