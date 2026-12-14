"""Verification tests for the 24-task OpenStudio benchmark harness and Markdown report."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_kit.benchmark_runner import BenchmarkRunner, OfflineOracleProvider
from agent_kit.evals.benchmark_tasks import get_benchmark_tasks

pytestmark = pytest.mark.slow


def test_offline_oracle_benchmark_suite_and_report(tmp_path: Path) -> None:
    """Verify all 56 tasks pass with OfflineOracleProvider and produce BENCHMARK_REPORT.md."""
    tasks = get_benchmark_tasks()
    assert len(tasks) == 56
    assert {t.category for t in tasks} == {
        "Canvas",
        "Document",
        "Timeline",
        "Cross-App",
        "Vector & Math",
        "Photoshop & Canva",
        "v2.0 Styles & Primitives",
        "v2.0 Hybrid & Packs",
        "v2.0 Charts & Manim",
        "v2.0 Markdown & QA",
        "v3.0 Spatial Compiler & Blocks",
        "v3.5 Craft & Determinism",
    }

    runner = BenchmarkRunner(provider=OfflineOracleProvider())
    results = runner.run_all(tasks)
    assert len(results) == 56
    assert all(r.repaired_pass for r in results)

    # Confirm genuine self-repair occurred on error-seeded tasks.
    repaired_after_error = [r for r in results if not r.first_shot_pass and r.repaired_pass]
    assert len(repaired_after_error) == 11
    caught_codes = {exc for r in repaired_after_error for exc in r.exceptions_caught}
    assert any("OS-E001" in code for code in caught_codes)
    assert any("OS-E002" in code for code in caught_codes)
    assert any("OS-E003" in code for code in caught_codes)
    assert any("OS-E101" in code for code in caught_codes)
    assert any("OS-E201" in code for code in caught_codes)
    assert any("OS-E301" in code for code in caught_codes)
    assert any("OS-E302" in code for code in caught_codes)

    report_path = runner.write_markdown_report(results, tmp_path / "BENCHMARK_REPORT.md")
    text = report_path.read_text(encoding="utf-8")
    assert "# OpenStudio LLM Benchmark Report" in text
    assert "56/56 (100.0%)" in text
