"""Phase 1 tests: host-first binary/library probing, SIL OFL font triad, and doctor CLI."""

from __future__ import annotations

import json

from openstudio import (
    FontRegistry,
    FontStyle,
    HostEnvironmentReport,
    HostToolStatus,
    probe_browser,
    probe_ffmpeg,
    probe_host_environment,
    probe_latex,
    probe_manim,
    probe_sklearn,
)
from openstudio.cli import main as cli_main


def test_host_tool_probing_and_2gb_budget() -> None:
    """Verify host tool probes return typed statuses and core package stays under 2 GB."""
    for fn in (probe_browser, probe_latex, probe_ffmpeg, probe_manim, probe_sklearn):
        st = fn()
        assert isinstance(st, HostToolStatus)
        assert st.source in {"host_binary", "python_extra", "bundled_fallback", "missing"}

    env = probe_host_environment()
    assert isinstance(env, HostEnvironmentReport)
    assert env.within_2gb_budget is True
    assert env.core_package_mb < 50.0
    assert env.bundled_fonts_mb > 1.0
    payload = env.to_dict()
    assert "tools" in payload
    assert set(payload["tools"].keys()) == {"browser", "latex", "ffmpeg", "manim", "sklearn"}


def test_bundled_sil_ofl_font_triad_and_css_rules() -> None:
    """Verify Inter, Source Serif 4, JetBrains Mono, and DejaVu Sans fallback resolve cleanly."""
    sans_reg = FontRegistry.resolve_ttf_path("sans", FontStyle.REGULAR)
    sans_med = FontRegistry.resolve_ttf_path("sans", FontStyle.MEDIUM)
    sans_sb = FontRegistry.resolve_ttf_path("sans", FontStyle.SEMIBOLD)
    sans_b = FontRegistry.resolve_ttf_path("sans", FontStyle.BOLD)
    assert sans_reg.name == "Inter-Regular.ttf"
    assert sans_med.name == "Inter-Medium.ttf"
    assert sans_sb.name == "Inter-SemiBold.ttf"
    assert sans_b.name == "Inter-Bold.ttf"

    serif_reg = FontRegistry.resolve_ttf_path("serif", FontStyle.REGULAR)
    serif_it = FontRegistry.resolve_ttf_path("serif", FontStyle.ITALIC)
    serif_sb = FontRegistry.resolve_ttf_path("serif", FontStyle.SEMIBOLD)
    serif_b = FontRegistry.resolve_ttf_path("serif", FontStyle.BOLD)
    assert serif_reg.name == "SourceSerif4-Regular.ttf"
    assert serif_it.name == "SourceSerif4-Italic.ttf"
    assert serif_sb.name == "SourceSerif4-SemiBold.ttf"
    assert serif_b.name == "SourceSerif4-Bold.ttf"

    mono_reg = FontRegistry.resolve_ttf_path("mono", FontStyle.REGULAR)
    mono_med = FontRegistry.resolve_ttf_path("mono", FontStyle.MEDIUM)
    mono_b = FontRegistry.resolve_ttf_path("mono", FontStyle.BOLD)
    assert mono_reg.name == "JetBrainsMono-Regular.ttf"
    assert mono_med.name == "JetBrainsMono-Medium.ttf"
    assert mono_b.name == "JetBrainsMono-Bold.ttf"

    sym = FontRegistry.resolve_symbol_fallback_path()
    assert sym is not None and sym.name == "DejaVuSans.ttf"

    # Unicode arrows & math symbols are covered cleanly by the triad + DejaVu fallback.
    assert FontRegistry.check_glyph_coverage("A → B Δ ✓ •", family="sans") == []
    assert FontRegistry.check_glyph_coverage("A → B Δ ✓ •", family="mono") == []

    css = FontRegistry.css_font_face_rules()
    assert "@font-face" in css
    assert "'Inter'" in css
    assert "'Source Serif 4'" in css
    assert "'JetBrains Mono'" in css
    assert "'DejaVu Sans'" in css


def test_openstudio_doctor_includes_host_environment(capsys: object) -> None:
    """Verify `openstudio doctor` emits JSON including host_environment and triad fonts."""
    code = cli_main(["doctor"])
    assert code == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    data = json.loads(captured.out)
    assert data["status"] == "OK"
    assert data["headless_isolated"] is True
    assert "host_environment" in data
    assert data["host_environment"]["within_2gb_budget"] is True
    assert data["ttf_sans"].endswith("Inter-Regular.ttf")
    assert data["ttf_serif"].endswith("SourceSerif4-Regular.ttf")
    assert data["ttf_mono"].endswith("JetBrainsMono-Regular.ttf")
