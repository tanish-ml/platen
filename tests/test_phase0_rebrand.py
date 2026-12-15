"""Phase 0 tests: Platen rebrand, openstudio deprecation shim, <pl-*> tags, and PL-*/legacy_code."""

from __future__ import annotations

import importlib
import sys
import warnings

from platen import Canvas, Style, tag_schema_summary
from platen.canvas.html_tags import expand_pl_tags
from platen.compiler.diagnostics import SpatialDiagnostic
from platen.compiler.lint import AestheticWarning
from platen.core.errors import SpatialBoundsError


def test_openstudio_deprecation_shim_forwards_to_platen() -> None:
    """Importing openstudio emits DeprecationWarning and forwards symbols to platen."""
    sys.modules.pop("openstudio", None)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        os_mod = importlib.import_module("openstudio")
        assert any(issubclass(w.category, DeprecationWarning) for w in caught)
    assert os_mod.Canvas is Canvas
    assert os_mod.Style is Style

    sub = importlib.import_module("openstudio.styles.core")
    assert sub.Style is Style


def test_pl_tags_canonical_and_legacy_os_tags_aliased() -> None:
    """<pl-*> tags are canonical in tag_schema_summary and <os-*> aliases still expand."""
    summary = tag_schema_summary()
    assert "pl-icon" in summary["registered_tags"]
    assert "pl-illustration" in summary["registered_tags"]

    st = Style.get("MidnightPro")
    pl_html = expand_pl_tags('<pl-icon name="zap" size="20" />', style=st)
    os_html = expand_pl_tags('<os-icon name="zap" size="20" />', style=st)
    assert "<svg" in pl_html
    assert pl_html == os_html


def test_canonical_pl_codes_and_legacy_code_property() -> None:
    """Errors, diagnostics, and warnings emit PL-* codes and expose .legacy_code OS-*."""
    err = SpatialBoundsError("overflow")
    assert err.code == "PL-E001"
    assert err.legacy_code == "OS-E001"

    diag = SpatialDiagnostic(
        code="PL-E002",
        slug="ElementOverlap",
        target_id="sub",
        severity=12.0,
        message="overlap",
    )
    assert diag.legacy_code == "OS-E002"

    warn = AestheticWarning(
        code="PL-W201",
        slug="MarginAsymmetry",
        target_id="canvas",
        message="asym",
    )
    assert warn.legacy_code == "OS-W201"
