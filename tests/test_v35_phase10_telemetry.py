"""Phase 10 tests: Turn-1 friction telemetry in SessionTelemetry and MCP render_and_audit()."""

from __future__ import annotations

from openstudio.core.perf import SessionTelemetry


def test_session_telemetry_records_and_snapshots_cleanly() -> None:
    """Verify SessionTelemetry tracks tool calls, render_ms, autofix, icons, and OS errors."""
    tel = SessionTelemetry()
    tel.record(render_ms=125.4, autofix_repairs=2, unknown_icon_warnings=1, os_errors=0)
    tel.record(render_ms=42.1, autofix_repairs=0, unknown_icon_warnings=0, os_errors=1)
    snap = tel.snapshot()
    assert snap["tool_calls"] == 2
    assert snap["render_ms"] == 167.5
    assert snap["autofix_repairs"] == 2
    assert snap["unknown_icon_warnings"] == 1
    assert snap["os_errors"] == 1
    assert 0.0 <= float(snap["cache_hit_ratio"]) <= 1.0
