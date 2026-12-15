"""Deterministic cross-OS ``BrowserPool`` with strict ``PL-E601`` request sandboxing."""

from __future__ import annotations

import asyncio
import concurrent.futures
import html as html_lib
import importlib.util
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from PIL import Image, ImageDraw

from platen.canvas.effects import parse_hex_color
from platen.core.errors import SandboxSecurityError
from platen.core.fonts import FontRegistry, FontStyle
from platen.core.probe import probe_browser

CHROMIUM_DETERMINISTIC_FLAGS: tuple[str, ...] = (
    "--headless=new",
    "--disable-gpu",
    "--default-background-color=00000000",
    "--font-render-hinting=none",
    "--disable-skia-runtime-opts",
    "--force-device-scale-factor=1",
    "--allow-file-access-from-files",
    "--hide-scrollbars",
    "--no-first-run",
)


@dataclass(frozen=True, slots=True)
class BrowserSandboxPolicy:
    """Enforce zero-network, path-jailed request rules for headless Chromium rendering.

    Pre-registers bundled fonts, ``~/.openstudio/packs/`` (tolerating a missing or empty
    directory cleanly for Phase 6), and ``workspace/``.
    """

    workspace_root: Path = field(default_factory=lambda: (Path.cwd() / "workspace").resolve())
    packs_root: Path = field(
        default_factory=lambda: (Path.home() / ".openstudio" / "packs").resolve()
    )
    fonts_root: Path = field(
        default_factory=lambda: (
            Path(__file__).resolve().parent.parent / "assets" / "fonts"
        ).resolve()
    )

    def allowed_roots(self) -> tuple[Path, ...]:
        """Return all permitted filesystem roots for ``file://`` asset loads."""
        return (self.fonts_root, self.packs_root, self.workspace_root)

    def is_request_url_allowed(self, url: str) -> bool:
        """Return ``True`` only for ``data:``, ``about:blank``, or jailed ``file://`` URIs."""
        raw = url.strip()
        low = raw.lower()
        if low in {"about:blank", ""} or low.startswith("data:"):
            return True
        if low.startswith(("http://", "https://", "ws://", "wss://", "ftp://")):
            return False
        if low.startswith("file://"):
            parsed = urlparse(raw)
            path_str = unquote(parsed.path)
            if len(path_str) >= 3 and path_str[0] == "/" and path_str[2] == ":":
                path_str = path_str[1:]
            candidate = Path(path_str).resolve()
            for root in self.allowed_roots():
                try:
                    candidate.relative_to(root)
                    return True
                except ValueError:
                    continue
            return False
        return False

    def validate_html_markup(self, markup: str) -> None:
        """Reject ``<script>``, external URLs, remote ``@import``, and unjailed ``file:///``."""
        if re.search(r"<\s*script\b", markup, flags=re.IGNORECASE):
            raise SandboxSecurityError(
                "Arbitrary <script> execution is blocked inside HtmlBlock.",
                remediation=(
                    "Remove <script> tags and drive dynamic animations via CSS custom "
                    "properties (--frame, --progress, --scale, --opacity)."
                ),
                details={"violation": "script_tag"},
            )
        if re.search(r"@import\s+(?:url\()?['\"]?\s*https?://", markup, flags=re.IGNORECASE):
            raise SandboxSecurityError(
                "Remote CSS @import is blocked inside offline HtmlBlock.",
                remediation="Use bundled Tailwind-Lite utilities and Style.to_css_vars().",
                details={"violation": "remote_import"},
            )
        for match in re.finditer(
            r"""(?:src|href|url)\s*(?:=|\()\s*['"]?([^'"\)\s>]+)""",
            markup,
            flags=re.IGNORECASE,
        ):
            target = match.group(1).strip()
            if target.startswith("#") or target.startswith("var("):
                continue
            if target.lower().startswith(
                ("http://", "https://", "file://")
            ) and not self.is_request_url_allowed(target):
                raise SandboxSecurityError(
                    f"Blocked disallowed external or unjailed URL {target!r} in HtmlBlock.",
                    remediation=(
                        "Load only bundled fonts, ~/.openstudio/packs/ assets, or "
                        "jailed workspace/ files."
                    ),
                    details={"url": target, "violation": "disallowed_url"},
                )


def _strip_tags_to_lines(markup: str) -> list[str]:
    """Extract clean readable text lines from HTML markup for offline fallback rendering."""
    no_style = re.sub(r"<style[^>]*>.*?</style>", "", markup, flags=re.IGNORECASE | re.DOTALL)
    spaced = re.sub(
        r"</?(?:div|p|h[1-6]|li|br|section|article|header|footer)[^>]*>",
        "\n",
        no_style,
        flags=re.IGNORECASE,
    )
    plain = re.sub(r"<[^>]+>", " ", spaced)
    plain = html_lib.unescape(plain)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in plain.splitlines()]
    return [ln for ln in lines if ln]


def _render_html_offline_fallback(
    full_html: str,
    width: int,
    height: int,
    *,
    bg_hex: str = "#0B1120",
    fg_hex: str = "#F8FAFC",
    accent_hex: str = "#38BDF8",
) -> tuple[Image.Image, list[dict[str, Any]]]:
    """Render a deterministic offline RGBA card with transparent outer corners."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = max(16, min(36, width // 20))
    draw.rounded_rectangle(
        [(0, 0), (width - 1, height - 1)],
        radius=16,
        fill=parse_hex_color(bg_hex),
        outline=parse_hex_color(accent_hex),
        width=2,
    )
    lines = _strip_tags_to_lines(full_html)
    dom_nodes: list[dict[str, Any]] = []
    cursor_y = float(pad)
    for idx, line in enumerate(lines[:12]):
        fsize = 28 if idx == 0 else 18
        fstyle = FontStyle.BOLD if idx == 0 else FontStyle.REGULAR
        font = FontRegistry.get_pil_font("sans", fstyle, fsize)
        wrapped, mw, mh = FontRegistry.wrap_and_measure_text(
            line,
            family="sans",
            style=fstyle,
            font_size=float(fsize),
            max_width=float(width - 2 * pad),
        )
        for wline in wrapped:
            if cursor_y + fsize > height - pad:
                break
            draw.text((pad, round(cursor_y)), wline, font=font, fill=parse_hex_color(fg_hex))
            cursor_y += fsize * 1.3
        dom_nodes.append(
            {
                "id": f"node_{idx}",
                "text": line,
                "rect": {
                    "x": float(pad),
                    "y": max(float(pad), cursor_y - mh),
                    "width": mw,
                    "height": mh,
                },
                "color": fg_hex,
                "background": bg_hex,
            }
        )
        cursor_y += 8.0
    return img, dom_nodes


def is_browser_disabled() -> bool:
    """Return ``True`` if ``PLATEN_DISABLE_BROWSER=1`` or ``OPENSTUDIO_DISABLE_BROWSER=1``."""
    for key in ("PLATEN_DISABLE_BROWSER", "OPENSTUDIO_DISABLE_BROWSER"):
        val = os.environ.get(key, "").strip().lower()
        if val in {"1", "true", "yes", "on"}:
            return True
    return False


class BrowserPool:
    """Manage deterministic headless Chromium rendering with offline fallback & sandboxing.

    Parameters
    ----------
    policy : BrowserSandboxPolicy or None, default=None
        Sandbox policy governing allowed ``file://`` roots and blocking SSRF / scripts.
    prefer_host_browser : bool, default=False
        When ``True``, attempts host Chrome/Edge CLI screenshot if Playwright is absent;
        defaults to ``False`` for ultra-fast deterministic offline rendering in unit tests.
    """

    def __init__(
        self,
        policy: BrowserSandboxPolicy | None = None,
        *,
        prefer_host_browser: bool = True,
    ) -> None:
        self._policy = policy if policy is not None else BrowserSandboxPolicy()
        self._prefer_host_browser = prefer_host_browser
        self._browser_status = probe_browser()
        self.last_render_backend: str = "fallback"

    @property
    def policy(self) -> BrowserSandboxPolicy:
        """Return the active ``BrowserSandboxPolicy``."""
        return self._policy

    @property
    def prefer_host_browser(self) -> bool:
        """Return whether host Chromium/Playwright rendering is enabled."""
        return self._prefer_host_browser

    def _run_playwright_shot(
        self,
        full_html: str,
        width: int,
        height: int,
    ) -> Image.Image | None:
        """Capture a transparent screenshot via Playwright Chromium if installed."""
        if is_browser_disabled():
            return None
        if importlib.util.find_spec("playwright") is None:
            return None
        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

            launch_kwargs: dict[str, Any] = {
                "headless": True,
                "args": [
                    "--disable-gpu",
                    "--font-render-hinting=none",
                    "--disable-skia-runtime-opts",
                    "--force-device-scale-factor=1",
                    "--allow-file-access-from-files",
                ],
            }
            if self._browser_status.path:
                launch_kwargs["executable_path"] = self._browser_status.path

            with tempfile.TemporaryDirectory(prefix="os_pw_") as tmpdir:
                html_path = Path(tmpdir) / "frame.html"
                png_path = Path(tmpdir) / "frame.png"
                html_path.write_text(full_html, encoding="utf-8")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(**launch_kwargs)
                    try:
                        page = browser.new_page(viewport={"width": width, "height": height})

                        def _route_guard(route: Any) -> None:
                            url = str(route.request.url)
                            if (
                                url == html_path.resolve().as_uri()
                                or self._policy.is_request_url_allowed(url)
                            ):
                                route.continue_()
                            else:
                                route.abort()

                        page.route("**/*", _route_guard)
                        page.goto(html_path.resolve().as_uri(), wait_until="load")
                        page.evaluate("() => document.fonts ? document.fonts.ready : null")
                        page.screenshot(path=str(png_path), omit_background=True)
                    finally:
                        browser.close()
                if png_path.is_file():
                    with Image.open(png_path) as shot:
                        return shot.convert("RGBA").resize(
                            (width, height), Image.Resampling.LANCZOS
                        )
        except Exception:  # noqa: BLE001
            return None
        return None

    def _run_host_browser_shot(
        self,
        full_html: str,
        width: int,
        height: int,
    ) -> Image.Image | None:
        """Capture a transparent screenshot via host Chromium/Edge CLI with isolated pipes."""
        if not self._browser_status.path:
            return None
        with tempfile.TemporaryDirectory(prefix="os_html_") as tmpdir:
            html_path = Path(tmpdir) / "frame.html"
            png_path = Path(tmpdir) / "frame.png"
            html_path.write_text(full_html, encoding="utf-8")
            cmd = [
                self._browser_status.path,
                *CHROMIUM_DETERMINISTIC_FLAGS,
                f"--window-size={width},{height}",
                f"--screenshot={png_path}",
                html_path.resolve().as_uri(),
            ]
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=12.0,
                check=False,
            )
            if proc.returncode == 0 and png_path.is_file():
                with Image.open(png_path) as shot:
                    return shot.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
        return None

    def _dispatch_browser_shot(
        self,
        full_html: str,
        width: int,
        height: int,
    ) -> Image.Image | None:
        """Try Playwright first, then host Chromium/Edge CLI."""
        img = self._run_playwright_shot(full_html, width, height)
        if img is not None:
            return img
        return self._run_host_browser_shot(full_html, width, height)

    def render_html(
        self,
        full_html: str,
        *,
        width: int = 800,
        height: int = 450,
        bg_hex: str = "#0B1120",
        fg_hex: str = "#F8FAFC",
        accent_hex: str = "#38BDF8",
    ) -> tuple[Image.Image, list[dict[str, Any]]]:
        """Validate ``full_html`` against ``PL-E601`` and render to ``(Image, dom_nodes)``."""
        self._policy.validate_html_markup(full_html)
        w = max(1, int(width))
        h = max(1, int(height))

        if (
            not is_browser_disabled()
            and self._prefer_host_browser
            and self._browser_status.available
        ):
            try:
                in_asyncio = False
                try:
                    asyncio.get_running_loop()
                    in_asyncio = True
                except RuntimeError:
                    in_asyncio = False

                if in_asyncio:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                        img = pool.submit(self._dispatch_browser_shot, full_html, w, h).result(
                            timeout=15.0
                        )
                else:
                    img = self._dispatch_browser_shot(full_html, w, h)

                if img is not None:
                    self.last_render_backend = "chromium"
                    _, dom_nodes = _render_html_offline_fallback(
                        full_html, w, h, bg_hex=bg_hex, fg_hex=fg_hex, accent_hex=accent_hex
                    )
                    return img, dom_nodes
            except Exception:  # noqa: BLE001
                pass

        self.last_render_backend = "fallback"
        return _render_html_offline_fallback(
            full_html, w, h, bg_hex=bg_hex, fg_hex=fg_hex, accent_hex=accent_hex
        )


GLOBAL_BROWSER_POOL: BrowserPool = BrowserPool()

__all__ = [
    "BrowserPool",
    "BrowserSandboxPolicy",
    "CHROMIUM_DETERMINISTIC_FLAGS",
    "GLOBAL_BROWSER_POOL",
]
