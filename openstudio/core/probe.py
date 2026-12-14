"""Host-first binary and optional library probing for OpenStudio v2.0 zero-bloat runtime."""

from __future__ import annotations

import functools
import importlib.util
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_DESKTOP_BUDGET_MB: float = 2048.0


@dataclass(frozen=True, slots=True)
class HostToolStatus:
    """Describe availability and resolution source of an external tool or Python extra.

    Parameters
    ----------
    name : str
        Logical capability identifier (e.g. ``"browser"``, ``"latex"``, ``"ffmpeg"``).
    available : bool
        ``True`` if a usable host binary, optional extra, or bundled fallback is present.
    source : str
        Resolution source (``"host_binary"``, ``"python_extra"``, ``"bundled_fallback"``,
        or ``"missing"``).
    path : str or None, default=None
        Resolved binary path or module location when available.
    version : str or None, default=None
        Detected tool or package version string when available.
    notes : str, default=""
        Human-readable diagnostic or install hint (for example ``pip install openstudio-ai[web]``).
    """

    name: str
    available: bool
    source: str
    path: str | None = None
    version: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize tool status into a JSON-compatible dictionary."""
        return {
            "name": self.name,
            "available": self.available,
            "source": self.source,
            "path": self.path,
            "version": self.version,
            "notes": self.notes,
        }


@dataclass(frozen=True, slots=True)
class HostEnvironmentReport:
    """Aggregate host tool probes, bundled font triad status, and footprint budget compliance.

    Parameters
    ----------
    browser : HostToolStatus
        Headless Chromium / Chrome / Edge / Playwright availability.
    latex : HostToolStatus
        Host Tectonic / XeLaTeX / pdfLaTeX or ``matplotlib.mathtext`` availability.
    ffmpeg : HostToolStatus
        Host FFmpeg or ``imageio-ffmpeg`` availability.
    manim : HostToolStatus
        Host Manim CLI or Python library availability.
    sklearn : HostToolStatus
        Optional ``scikit-learn`` availability.
    bundled_fonts_mb : float
        Disk footprint in megabytes of ``openstudio/assets/fonts/``.
    core_package_mb : float
        Disk footprint in megabytes of the ``openstudio/`` package tree.
    within_2gb_budget : bool
        ``True`` when the core package footprint is strictly within the 2 GB budget.
    """

    browser: HostToolStatus
    latex: HostToolStatus
    ffmpeg: HostToolStatus
    manim: HostToolStatus
    sklearn: HostToolStatus
    bundled_fonts_mb: float
    core_package_mb: float
    within_2gb_budget: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize the complete host environment report into a JSON-compatible dict."""
        return {
            "platform": platform.system(),
            "tools": {
                "browser": self.browser.to_dict(),
                "latex": self.latex.to_dict(),
                "ffmpeg": self.ffmpeg.to_dict(),
                "manim": self.manim.to_dict(),
                "sklearn": self.sklearn.to_dict(),
            },
            "bundled_fonts_mb": round(self.bundled_fonts_mb, 3),
            "core_package_mb": round(self.core_package_mb, 3),
            "budget_mb": _DESKTOP_BUDGET_MB,
            "within_2gb_budget": self.within_2gb_budget,
        }


def _first_existing(candidates: list[Path]) -> Path | None:
    """Return the first existing file path from ``candidates``."""
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _read_version_line(binary: str, flag: str = "--version") -> str | None:
    """Run ``binary --version`` with a tight timeout and return the first output line."""
    try:
        proc = subprocess.run(
            [binary, flag],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        raw = (proc.stdout or proc.stderr or "").strip()
        return raw.splitlines()[0][:120] if raw else None
    except Exception:  # noqa: BLE001
        return None


def probe_browser() -> HostToolStatus:
    """Probe host Chrome/Edge/Chromium binaries before falling back to ``playwright``.

    Returns
    -------
    HostToolStatus
        Detected headless browser capability and path.
    """
    for exe in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(exe)
        if found:
            return HostToolStatus(
                name="browser",
                available=True,
                source="host_binary",
                path=found,
                notes="Host Chromium/Edge binary detected on PATH.",
            )

    standard_paths: list[Path] = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
        Path("/usr/bin/chromium-browser"),
    ]
    found_path = _first_existing(standard_paths)
    if found_path is not None:
        return HostToolStatus(
            name="browser",
            available=True,
            source="host_binary",
            path=str(found_path),
            notes="Host Chromium/Edge binary detected at standard OS install location.",
        )

    if importlib.util.find_spec("playwright") is not None:
        return HostToolStatus(
            name="browser",
            available=True,
            source="python_extra",
            path="playwright",
            notes="Playwright Python extra installed.",
        )

    return HostToolStatus(
        name="browser",
        available=False,
        source="missing",
        notes="Install Chrome/Edge on host or `pip install openstudio-ai[web]`.",
    )


def probe_latex() -> HostToolStatus:
    """Probe host Tectonic / XeLaTeX / pdfLaTeX binaries or ``matplotlib.mathtext``.

    Returns
    -------
    HostToolStatus
        Detected LaTeX rendering capability.
    """
    for exe in ("tectonic", "xelatex", "pdflatex"):
        found = shutil.which(exe)
        if found:
            return HostToolStatus(
                name="latex",
                available=True,
                source="host_binary",
                path=found,
                version=_read_version_line(found),
                notes=f"Host TeX engine ({exe}) detected on PATH.",
            )

    if importlib.util.find_spec("matplotlib") is not None:
        return HostToolStatus(
            name="latex",
            available=True,
            source="python_extra",
            path="matplotlib.mathtext",
            notes="Offline pure-Python matplotlib.mathtext fallback available.",
        )

    return HostToolStatus(
        name="latex",
        available=True,
        source="bundled_fallback",
        path="openstudio.canvas.latex_block",
        notes="Using built-in deterministic math-typography fallback (install TeX or [latex]).",
    )


def probe_ffmpeg() -> HostToolStatus:
    """Probe host ``ffmpeg`` binary before falling back to ``imageio-ffmpeg``.

    Returns
    -------
    HostToolStatus
        Detected FFmpeg video/audio encoding capability.
    """
    found = shutil.which("ffmpeg")
    if found:
        return HostToolStatus(
            name="ffmpeg",
            available=True,
            source="host_binary",
            path=found,
            version=_read_version_line(found, "-version"),
            notes="Host FFmpeg binary detected on PATH.",
        )
    if importlib.util.find_spec("imageio_ffmpeg") is not None:
        try:
            import imageio_ffmpeg

            exe_path = str(imageio_ffmpeg.get_ffmpeg_exe())
            return HostToolStatus(
                name="ffmpeg",
                available=True,
                source="bundled_fallback",
                path=exe_path,
                notes="Using imageio-ffmpeg binary fallback.",
            )
        except Exception:  # noqa: BLE001
            pass
    return HostToolStatus(
        name="ffmpeg",
        available=False,
        source="missing",
        notes="Install FFmpeg on host or install imageio-ffmpeg.",
    )


def probe_manim() -> HostToolStatus:
    """Probe host ``manim`` CLI or optional ``openstudio[manim]`` Python package.

    Returns
    -------
    HostToolStatus
        Detected Manim capability.
    """
    found = shutil.which("manim")
    if found:
        return HostToolStatus(
            name="manim",
            available=True,
            source="host_binary",
            path=found,
            notes="Host Manim CLI detected on PATH.",
        )
    if importlib.util.find_spec("manim") is not None:
        return HostToolStatus(
            name="manim",
            available=True,
            source="python_extra",
            path="manim",
            notes="Manim Python package installed.",
        )
    return HostToolStatus(
        name="manim",
        available=False,
        source="missing",
        notes="Optional: install via `pip install openstudio-ai[manim]`.",
    )


def probe_sklearn() -> HostToolStatus:
    """Probe optional ``scikit-learn`` library availability.

    Returns
    -------
    HostToolStatus
        Detected scikit-learn capability.
    """
    if importlib.util.find_spec("sklearn") is not None:
        return HostToolStatus(
            name="sklearn",
            available=True,
            source="python_extra",
            path="sklearn",
            notes="scikit-learn Python extra installed.",
        )
    return HostToolStatus(
        name="sklearn",
        available=False,
        source="missing",
        notes="Optional: install via `pip install openstudio-ai[ml]`.",
    )


def _dir_size_mb(root: Path) -> float:
    """Compute recursive directory size in megabytes."""
    if not root.exists():
        return 0.0
    total = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    return total / (1024.0 * 1024.0)


@functools.lru_cache(maxsize=1)
def probe_host_environment() -> HostEnvironmentReport:
    """Probe all host binaries, optional extras, and package footprint budget compliance.

    Returns
    -------
    HostEnvironmentReport
        Aggregated host capability and footprint report.

    Examples
    --------
    >>> report = probe_host_environment()
    >>> report.within_2gb_budget
    True
    """
    pkg_root = Path(__file__).resolve().parent.parent
    fonts_dir = pkg_root / "assets" / "fonts"
    fonts_mb = _dir_size_mb(fonts_dir)
    core_mb = _dir_size_mb(pkg_root)
    return HostEnvironmentReport(
        browser=probe_browser(),
        latex=probe_latex(),
        ffmpeg=probe_ffmpeg(),
        manim=probe_manim(),
        sklearn=probe_sklearn(),
        bundled_fonts_mb=fonts_mb,
        core_package_mb=core_mb,
        within_2gb_budget=core_mb <= _DESKTOP_BUDGET_MB,
    )


__all__ = [
    "HostEnvironmentReport",
    "HostToolStatus",
    "probe_browser",
    "probe_ffmpeg",
    "probe_host_environment",
    "probe_latex",
    "probe_manim",
    "probe_sklearn",
]
