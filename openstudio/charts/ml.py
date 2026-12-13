"""Style-locked ML & Scikit-learn visualizers (ConfusionMatrix, ROC, Residuals, Importance)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from PIL import Image

from openstudio.canvas.project import Canvas
from openstudio.charts.core import BarChart, _resolve_style
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.styles.core import Style


@dataclass(slots=True)
class ConfusionMatrix:
    """Style-locked classification confusion matrix heatmap rendered to ``Canvas``."""

    y_true: Sequence[int]
    y_pred: Sequence[int]
    class_names: Sequence[str] | None = None
    title: str = "Confusion Matrix"
    width: int = 560
    height: int = 480
    style: Style | str | None = None

    def compute_matrix(self) -> tuple[np.ndarray[tuple[int, int], np.dtype[np.int64]], list[str]]:
        """Compute deterministic ``(K, K)`` integer confusion matrix without requiring sklearn."""
        yt = np.asarray(self.y_true, dtype=np.int64)
        yp = np.asarray(self.y_pred, dtype=np.int64)
        classes = sorted(set(yt.tolist()) | set(yp.tolist()))
        k = max(1, len(classes))
        idx_map = {cls_val: i for i, cls_val in enumerate(classes)}
        mat = np.zeros((k, k), dtype=np.int64)
        for t_val, p_val in zip(yt.tolist(), yp.tolist(), strict=True):
            mat[idx_map[t_val], idx_map[p_val]] += 1
        names = (
            [str(n) for n in self.class_names]
            if self.class_names is not None
            else [str(c) for c in classes]
        )
        return mat, names

    def render_canvas(self) -> Canvas:
        """Compile the confusion matrix into a style-locked ``Canvas``."""
        st = _resolve_style(self.style)
        mat, names = self.compute_matrix()
        k = mat.shape[0]
        max_v = max(int(np.max(mat)), 1)

        c = Canvas(self.width, self.height, background=st.palette.bg_primary, id="confusion_matrix")
        pad_l, pad_t, pad_r, pad_b = 96.0, 72.0, 32.0, 56.0
        cell_w = (self.width - pad_l - pad_r) / k
        cell_h = (self.height - pad_t - pad_b) / k

        with c.transaction("render_confusion_matrix", validate_bounds=False):
            c.add_text(
                self.title,
                x=pad_l,
                y=18.0,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=22,
                color=st.palette.text_primary,
                id="cm_title",
            )
            for r in range(k):
                c.add_text(
                    names[r][:10],
                    x=16.0,
                    y=pad_t + r * cell_h + cell_h / 2.0 - 7.0,
                    font_family="mono",
                    font_size=12,
                    color=st.palette.text_secondary,
                    id=f"cm_row_{r}",
                )
                for col_i in range(k):
                    val = int(mat[r, col_i])
                    intensity = val / max_v
                    fill = st.palette.accent_bright if intensity >= 0.5 else st.palette.surface
                    txt_col = st.palette.bg_primary if intensity >= 0.5 else st.palette.text_primary
                    cx = pad_l + col_i * cell_w
                    cy = pad_t + r * cell_h
                    c.add_shape(
                        "rect",
                        x=cx + 2.0,
                        y=cy + 2.0,
                        width=max(8.0, cell_w - 4.0),
                        height=max(8.0, cell_h - 4.0),
                        fill=fill,
                        stroke=st.palette.border_subtle,
                        stroke_width=1.0,
                        corner_radius=8.0,
                        id=f"cm_cell_{r}_{col_i}",
                    )
                    lbl = str(val)
                    tw = FontRegistry.measure_pil_text_width(
                        lbl, family="mono", style=FontStyle.BOLD, font_size=18.0
                    )
                    c.add_text(
                        lbl,
                        x=cx + (cell_w - tw) / 2.0,
                        y=cy + (cell_h - 18.0) / 2.0,
                        font_family="mono",
                        font_style=FontStyle.BOLD,
                        font_size=18,
                        color=txt_col,
                        id=f"cm_val_{r}_{col_i}",
                    )
            for col_i in range(k):
                c.add_text(
                    names[col_i][:10],
                    x=pad_l + col_i * cell_w + cell_w / 2.0 - 16.0,
                    y=pad_t + k * cell_h + 12.0,
                    font_family="mono",
                    font_size=12,
                    color=st.palette.text_secondary,
                    id=f"cm_col_{col_i}",
                )
        return c

    def render_image(self) -> Image.Image:
        """Render the confusion matrix to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``ConfusionMatrix``."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


@dataclass(slots=True)
class FeatureImportance:
    """Style-locked ranked feature-importance visualizer."""

    feature_names: Sequence[str]
    importances: Sequence[float]
    title: str = "Feature Importance"
    width: int = 760
    height: int = 420
    style: Style | str | None = None

    def render_canvas(self) -> Canvas:
        """Compile ranked feature importances into a ``Canvas``."""
        pairs = sorted(
            zip(self.feature_names, self.importances, strict=True),
            key=lambda p: p[1],
            reverse=True,
        )
        chart = BarChart(
            labels=[str(n) for n, _ in pairs],
            series={"importance": [float(v) for _, v in pairs]},
            title=self.title,
            width=self.width,
            height=self.height,
            style=self.style,
            check_collisions=False,
        )
        return chart.render_canvas()

    def render_image(self) -> Image.Image:
        """Render feature importances to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``FeatureImportance`` chart."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


@dataclass(slots=True)
class RocCurve:
    """Style-locked Receiver Operating Characteristic (ROC) curve with AUC computation."""

    y_true: Sequence[int]
    y_scores: Sequence[float]
    title: str = "ROC Curve"
    width: int = 620
    height: int = 480
    style: Style | str | None = None

    def compute_roc(self) -> tuple[list[float], list[float], float]:
        """Compute ``(fpr, tpr, auc)`` deterministically in pure NumPy."""
        yt = np.asarray(self.y_true, dtype=np.int64)
        ys = np.asarray(self.y_scores, dtype=np.float64)
        order = np.argsort(-ys)
        yt_sorted = yt[order]
        pos = max(1, int((yt_sorted == 1).sum()))
        neg = max(1, int((yt_sorted == 0).sum()))
        tps = np.cumsum(yt_sorted == 1)
        fps = np.cumsum(yt_sorted == 0)
        fpr = [0.0, *(fps / neg).tolist(), 1.0]
        tpr = [0.0, *(tps / pos).tolist(), 1.0]
        auc = float(np.trapezoid(tpr, fpr))
        return fpr, tpr, auc

    def render_canvas(self) -> Canvas:
        """Compile the ROC curve with AUC badge into a ``Canvas``."""
        st = _resolve_style(self.style)
        fpr, tpr, auc = self.compute_roc()
        c = Canvas(self.width, self.height, background=st.palette.bg_primary, id="roc_curve")
        pad_l, pad_r, pad_t, pad_b = 72.0, 32.0, 68.0, 56.0
        plot_w = self.width - pad_l - pad_r
        plot_h = self.height - pad_t - pad_b
        pts = [
            (pad_l + x * plot_w, pad_t + (1.0 - y) * plot_h) for x, y in zip(fpr, tpr, strict=True)
        ]

        with c.transaction("render_roc", validate_bounds=False):
            c.add_text(
                f"{self.title} (AUC = {auc:.3f})",
                x=pad_l,
                y=18.0,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=22,
                color=st.palette.text_primary,
                id="roc_title",
            )
            c.add_shape(
                "rect",
                x=pad_l,
                y=pad_t,
                width=plot_w,
                height=plot_h,
                fill=st.palette.surface,
                stroke=st.palette.border_subtle,
                stroke_width=1.5,
                id="roc_frame",
            )
            c.add_path(
                points=[(pad_l, pad_t + plot_h), (pad_l + plot_w, pad_t)],
                stroke=st.palette.border_subtle,
                stroke_width=1.5,
                id="roc_diag",
            )
            c.add_path(points=pts, stroke=st.palette.accent_bright, stroke_width=3.0, id="roc_line")
        return c

    def render_image(self) -> Image.Image:
        """Render the ROC curve to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``RocCurve``."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


@dataclass(slots=True)
class ResidualPlot:
    """Style-locked regression residual scatter plot (``y_pred`` vs ``y_true - y_pred``)."""

    y_true: Sequence[float]
    y_pred: Sequence[float]
    title: str = "Residual Plot"
    width: int = 680
    height: int = 440
    style: Style | str | None = None

    def render_canvas(self) -> Canvas:
        """Compile the residual scatter plot into a ``Canvas``."""
        st = _resolve_style(self.style)
        yt = np.asarray(self.y_true, dtype=np.float64)
        yp = np.asarray(self.y_pred, dtype=np.float64)
        res = yt - yp

        c = Canvas(self.width, self.height, background=st.palette.bg_primary, id="residual_plot")
        pad_l, pad_r, pad_t, pad_b = 72.0, 32.0, 68.0, 56.0
        plot_w = self.width - pad_l - pad_r
        plot_h = self.height - pad_t - pad_b
        x_lo, x_hi = float(np.min(yp)), float(np.max(yp))
        x_span = max(x_hi - x_lo, 1e-6)
        r_max = max(float(np.max(np.abs(res))), 1e-6)

        with c.transaction("render_residuals", validate_bounds=False):
            c.add_text(
                self.title,
                x=pad_l,
                y=18.0,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=22,
                color=st.palette.text_primary,
                id="res_title",
            )
            zero_y = pad_t + plot_h / 2.0
            c.add_shape(
                "rect",
                x=pad_l,
                y=zero_y,
                width=plot_w,
                height=1.5,
                fill=st.palette.border_subtle,
                id="res_zero",
            )
            for idx, (xv, rv) in enumerate(zip(yp.tolist(), res.tolist(), strict=True)):
                px = pad_l + ((xv - x_lo) / x_span) * plot_w
                py = zero_y - (rv / r_max) * (plot_h * 0.45)
                c.add_shape(
                    "circle",
                    x=px - 4.0,
                    y=py - 4.0,
                    width=8.0,
                    height=8.0,
                    fill=st.palette.accent_bright,
                    id=f"res_pt_{idx}",
                )
        return c

    def render_image(self) -> Image.Image:
        """Render the residual plot to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``ResidualPlot``."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


__all__ = ["ConfusionMatrix", "FeatureImportance", "ResidualPlot", "RocCurve"]
