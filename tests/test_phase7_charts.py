"""Tests for Phase 7 style-locked charts, DataFrame/NumPy ingestion, and ML visualizers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from openstudio import (
    AreaChart,
    BarChart,
    ConfusionMatrix,
    ContrastError,
    Document,
    DonutChart,
    FeatureImportance,
    FlowDiagram,
    LayerOverlapError,
    LineChart,
    ResidualPlot,
    RocCurve,
    SafeScriptExecutor,
    SandboxPolicy,
    Sparkline,
)
from openstudio.sandbox import SCIENTIFIC_WHITELIST


class _FakeDataFrame:
    """Minimal duck-typed DataFrame mirroring pandas.DataFrame columns/values interface."""

    def __init__(self, data: dict[str, list[Any]]) -> None:
        self._data = data
        self.columns = list(data.keys())
        n_rows = len(next(iter(data.values()))) if data else 0
        self.values = np.array([[data[col][i] for col in self.columns] for i in range(n_rows)])

    def __getitem__(self, key: str) -> list[Any]:
        return self._data[key]


def test_core_charts_from_df_and_ndarray() -> None:
    """Verify BarChart, LineChart, AreaChart, DonutChart, Sparkline, and FlowDiagram render."""
    df = _FakeDataFrame({"quarter": ["Q1", "Q2", "Q3", "Q4"], "rev": [12.0, 19.5, 24.0, 31.2]})
    bar = BarChart.from_df(df, x="quarter", y="rev", title="Quarterly Revenue", style="MidnightPro")
    assert bar.render_image().size == (800, 440)

    arr = np.array([[10.0, 14.0], [18.0, 22.0], [26.0, 30.0]])
    line = LineChart.from_df(arr, title="NumPy Matrix", style="SwissEditorial")
    assert line.render_image().size == (800, 440)

    area = AreaChart.from_df(df, x="quarter", y="rev", title="Area Trend", style="Synthwave")
    assert area.render_image().size == (800, 440)

    donut = DonutChart.from_df(df, x="quarter", y="rev", title="Mix", style="MidnightPro")
    assert donut.render_image().size == (560, 400)

    spark = Sparkline.from_df(np.array([1.0, 3.0, 2.5, 5.0, 4.2]), style="CyberNeon")
    assert spark.render_image().size == (240, 64)

    flow = FlowDiagram(nodes=["Ingest", "Solve", "Audit", "Export"], title="Pipeline")
    assert flow.render_image().size == (860, 240)


def test_chart_label_collision_os_e002_and_contrast_os_e003() -> None:
    """Verify narrow chart tick collisions raise OS-E002 and low-contrast series raises OS-E003."""
    crowded = BarChart(
        labels=["VeryLongCategoryNameOne", "VeryLongCategoryNameTwo", "VeryLongCategoryNameThree"],
        series={"s": [10.0, 20.0, 30.0]},
        width=260,
        height=240,
        check_collisions=True,
    )
    with pytest.raises(LayerOverlapError) as exc_ov:
        crowded.render_canvas()
    assert exc_ov.value.code == "OS-E002"

    low_contrast = BarChart(
        labels=["A", "B"],
        series={"s": [5.0, 10.0]},
        style="MidnightPro",
        colors=["#0F172A"],
        check_contrast=True,
    )
    with pytest.raises(ContrastError) as exc_ct:
        low_contrast.render_canvas()
    assert exc_ct.value.code == "OS-E003"


def test_ml_visualizers_render_cleanly() -> None:
    """Verify ConfusionMatrix, FeatureImportance, RocCurve, and ResidualPlot render."""
    cm = ConfusionMatrix(
        y_true=[0, 0, 1, 1, 1, 0],
        y_pred=[0, 1, 1, 1, 0, 0],
        class_names=["Neg", "Pos"],
        style="MidnightPro",
    )
    mat, names = cm.compute_matrix()
    assert mat.tolist() == [[2, 1], [1, 2]]
    assert names == ["Neg", "Pos"]
    assert cm.render_image().size == (560, 480)

    fi = FeatureImportance(
        feature_names=["latency", "tokens", "depth"],
        importances=[0.52, 0.31, 0.17],
        style="WarmStudio",
    )
    assert fi.render_image().size == (760, 420)

    roc = RocCurve(
        y_true=[0, 0, 1, 1],
        y_scores=[0.1, 0.4, 0.35, 0.9],
        style="MidnightPro",
    )
    _, _, auc = roc.compute_roc()
    assert 0.5 <= auc <= 1.0
    assert roc.render_image().size == (620, 480)

    res = ResidualPlot(y_true=[1.0, 2.0, 3.0, 4.0], y_pred=[1.1, 1.8, 3.2, 3.9])
    assert res.render_image().size == (680, 440)


def test_document_add_table_direct_dataframe_and_ndarray_and_sandbox_whitelist(
    tmp_path: Path,
) -> None:
    """Verify ``doc.add_table(df)`` / ``doc.add_table(ndarray)`` and sandbox whitelist."""
    df = _FakeDataFrame({"Metric": ["P95", "WCAG"], "Value": ["38ms", "13.2:1"]})
    doc = Document(size="A4", title="DataFrame Table Test")
    with doc.transaction("tables"):
        t1 = doc.add_table(df)
        t2 = doc.add_table(np.array([[1, 2], [3, 4]]))
    assert t1.headers == ["Metric", "Value"]
    assert t1.rows == [["P95", "38ms"], ["WCAG", "13.2:1"]]
    assert t2.headers == ["Col 1", "Col 2"]
    assert doc.render_pdf_bytes().startswith(b"%PDF-")

    assert {"numpy", "pandas", "scipy", "sklearn"} <= SCIENTIFIC_WHITELIST
    executor = SafeScriptExecutor(SandboxPolicy(allowed_root=tmp_path, timeout_seconds=5.0))
    ns: dict[str, Any] = {}
    executor.execute("import numpy as np\nval = int(np.array([2, 3]).sum())\n", ns)
    assert ns["val"] == 5
