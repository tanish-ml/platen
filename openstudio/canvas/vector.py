"""Precision SVG-grade ``VectorPath``, 2D boolean operations, conic gradients, and pattern fills."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from openstudio.canvas.effects import (
    ConicGradient,
    PatternFill,
    render_conic_gradient,
    render_pattern_fill,
)
from openstudio.core.accel import evaluate_bezier_cubic, polygon_area_and_bounds
from openstudio.core.geometry import Rect


def _trace_mask_contour(
    mask: np.ndarray, ox: float, oy: float, scale: float
) -> list[tuple[float, float]]:
    """Trace the outer boundary of a 2D boolean mask via Moore-neighbor contour following."""
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    if xs.size < 3:
        return []
    # Start at the topmost, leftmost filled pixel (guaranteed to lie on the outer boundary).
    start_y = int(ys[0])
    start_x = int(xs[0])
    # 8-connected clockwise offsets starting from West (-1, 0).
    dirs = [(-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1)]
    contour: list[tuple[int, int]] = [(start_x, start_y)]
    cur_x, cur_y = start_x, start_y
    back_dir = 0  # came from West
    max_steps = int(xs.size) * 4 + 16
    for _ in range(max_steps):
        found = False
        for offset in range(1, 9):
            d_idx = (back_dir + offset) % 8
            nx = cur_x + dirs[d_idx][0]
            ny = cur_y + dirs[d_idx][1]
            if 0 <= nx < w and 0 <= ny < h and bool(mask[ny, nx]):
                cur_x, cur_y = nx, ny
                back_dir = (d_idx + 4) % 8
                if (cur_x, cur_y) == (start_x, start_y):
                    found = False
                    break
                contour.append((cur_x, cur_y))
                found = True
                break
        if not found:
            break
    if len(contour) < 3:
        return []
    stride = max(1, len(contour) // 200)
    chosen = contour[::stride]
    return [(ox + float(px) / scale, oy + float(py) / scale) for px, py in chosen]


@dataclass(slots=True)
class VectorPath:
    """Represent a fluent SVG-grade vector path supporting splines, arcs, and 2D booleans.

    Commands are stored as typed tuples ``(op, *coords)`` matching SVG path semantics:
    ``("M", x, y)``, ``("L", x, y)``, ``("Q", cx, cy, x, y)``,
    ``("C", c1x, c1y, c2x, c2y, x, y)``, and ``("Z",)``.
    """

    commands: list[tuple[Any, ...]] = field(default_factory=list)

    def move_to(self, x: float, y: float) -> VectorPath:
        """Start a new subpath at ``(x, y)``."""
        self.commands.append(("M", float(x), float(y)))
        return self

    def line_to(self, x: float, y: float) -> VectorPath:
        """Draw a straight line segment to ``(x, y)``."""
        self.commands.append(("L", float(x), float(y)))
        return self

    def quad_to(self, cx: float, cy: float, x: float, y: float) -> VectorPath:
        """Draw a quadratic Bezier curve with control ``(cx, cy)`` to ``(x, y)``."""
        self.commands.append(("Q", float(cx), float(cy), float(x), float(y)))
        return self

    def cubic_to(
        self, c1x: float, c1y: float, c2x: float, c2y: float, x: float, y: float
    ) -> VectorPath:
        """Draw a cubic Bezier curve via ``(c1x, c1y)`` and ``(c2x, c2y)`` to ``(x, y)``."""
        self.commands.append(
            ("C", float(c1x), float(c1y), float(c2x), float(c2y), float(x), float(y))
        )
        return self

    def arc_to(
        self,
        rx: float,
        ry: float,
        end_x: float,
        end_y: float,
        *,
        large_arc: bool = False,
        sweep: bool = True,
        steps: int = 24,
    ) -> VectorPath:
        """Approximate an elliptical arc from the current point to ``(end_x, end_y)``."""
        cur = self._current_point()
        if cur is None:
            return self.move_to(end_x, end_y)
        x0, y0 = cur
        dx = (end_x - x0) / 2.0
        dy = (end_y - y0) / 2.0
        r_x = max(1e-3, abs(float(rx)))
        r_y = max(1e-3, abs(float(ry)))
        scale_check = (dx * dx) / (r_x * r_x) + (dy * dy) / (r_y * r_y)
        if scale_check > 1.0:
            s = math.sqrt(scale_check)
            r_x *= s
            r_y *= s
        mx = (x0 + end_x) / 2.0
        my = (y0 + end_y) / 2.0
        sign = -1.0 if (large_arc == sweep) else 1.0
        num = max(0.0, r_x * r_x * r_y * r_y - r_x * r_x * dy * dy - r_y * r_y * dx * dx)
        den = max(1e-9, r_x * r_x * dy * dy + r_y * r_y * dx * dx)
        coef = sign * math.sqrt(num / den)
        cx = mx + coef * (r_x * dy / r_y)
        cy = my - coef * (r_y * dx / r_x)
        a0 = math.atan2((y0 - cy) / r_y, (x0 - cx) / r_x)
        a1 = math.atan2((end_y - cy) / r_y, (end_x - cx) / r_x)
        da = a1 - a0
        if sweep and da < 0.0:
            da += 2.0 * math.pi
        elif not sweep and da > 0.0:
            da -= 2.0 * math.pi
        for i in range(1, max(4, steps) + 1):
            ang = a0 + da * (i / float(max(4, steps)))
            self.line_to(cx + r_x * math.cos(ang), cy + r_y * math.sin(ang))
        return self

    def smooth_spline(
        self,
        points: Sequence[tuple[float, float]],
        *,
        closed: bool = False,
        tension: float = 0.5,
    ) -> VectorPath:
        """Convert an ordered point list into a smooth Catmull-Rom cubic Bezier spline."""
        pts = [(float(p[0]), float(p[1])) for p in points]
        if len(pts) < 2:
            if pts:
                self.move_to(pts[0][0], pts[0][1])
            return self
        self.move_to(pts[0][0], pts[0][1])
        n = len(pts)
        seg_count = n if closed else n - 1
        factor = float(tension) / 3.0
        for i in range(seg_count):
            p0 = pts[(i - 1) % n] if closed else pts[max(0, i - 1)]
            p1 = pts[i % n]
            p2 = pts[(i + 1) % n]
            p3 = pts[(i + 2) % n] if closed else pts[min(n - 1, i + 2)]
            c1x = p1[0] + (p2[0] - p0[0]) * factor
            c1y = p1[1] + (p2[1] - p0[1]) * factor
            c2x = p2[0] - (p3[0] - p1[0]) * factor
            c2y = p2[1] - (p3[1] - p1[1]) * factor
            self.cubic_to(c1x, c1y, c2x, c2y, p2[0], p2[1])
        if closed:
            self.close()
        return self

    def close(self) -> VectorPath:
        """Close the current subpath with an SVG ``Z`` command."""
        self.commands.append(("Z",))
        return self

    @property
    def is_closed(self) -> bool:
        """Return ``True`` if the path contains a closing ``Z`` command."""
        return any(cmd[0] == "Z" for cmd in self.commands)

    def _current_point(self) -> tuple[float, float] | None:
        for cmd in reversed(self.commands):
            if cmd[0] in {"M", "L"}:
                return (float(cmd[1]), float(cmd[2]))
            if cmd[0] == "Q":
                return (float(cmd[3]), float(cmd[4]))
            if cmd[0] == "C":
                return (float(cmd[5]), float(cmd[6]))
        return None

    def to_svg_d(self) -> str:
        """Serialize path commands into a standards-compliant SVG ``d`` attribute string."""
        parts: list[str] = []
        for cmd in self.commands:
            op = cmd[0]
            if op in {"M", "L"}:
                parts.append(f"{op} {cmd[1]:.2f} {cmd[2]:.2f}")
            elif op == "Q":
                parts.append(f"Q {cmd[1]:.2f} {cmd[2]:.2f} {cmd[3]:.2f} {cmd[4]:.2f}")
            elif op == "C":
                parts.append(
                    f"C {cmd[1]:.2f} {cmd[2]:.2f} {cmd[3]:.2f} {cmd[4]:.2f} "
                    f"{cmd[5]:.2f} {cmd[6]:.2f}"
                )
            elif op == "Z":
                parts.append("Z")
        return " ".join(parts)

    def sample_points(self, segments_per_curve: int = 24) -> list[tuple[float, float]]:
        """Flatten all path commands into a dense list of ``(x, y)`` sample points."""
        pts: list[tuple[float, float]] = []
        cur: tuple[float, float] = (0.0, 0.0)
        start: tuple[float, float] = (0.0, 0.0)
        n = max(4, int(segments_per_curve))

        for cmd in self.commands:
            op = cmd[0]
            if op == "M":
                cur = (float(cmd[1]), float(cmd[2]))
                start = cur
                pts.append(cur)
            elif op == "L":
                cur = (float(cmd[1]), float(cmd[2]))
                pts.append(cur)
            elif op == "Q":
                p0 = cur
                ctrl = (float(cmd[1]), float(cmd[2]))
                p1 = (float(cmd[3]), float(cmd[4]))
                for i in range(1, n + 1):
                    t = i / float(n)
                    mt = 1.0 - t
                    pts.append(
                        (
                            mt * mt * p0[0] + 2.0 * mt * t * ctrl[0] + t * t * p1[0],
                            mt * mt * p0[1] + 2.0 * mt * t * ctrl[1] + t * t * p1[1],
                        )
                    )
                cur = p1
            elif op == "C":
                p0 = cur
                c1 = (float(cmd[1]), float(cmd[2]))
                c2 = (float(cmd[3]), float(cmd[4]))
                p1 = (float(cmd[5]), float(cmd[6]))
                sampled = evaluate_bezier_cubic(p0, c1, c2, p1, segments=n)
                pts.extend(sampled[1:])
                cur = p1
            elif op == "Z":
                if pts and pts[-1] != start:
                    pts.append(start)
                cur = start
        return pts

    def bounds(self) -> Rect:
        """Compute the axis-aligned bounding ``Rect`` of this vector path."""
        pts = self.sample_points()
        if not pts:
            return Rect(0.0, 0.0, 0.0, 0.0)
        _, min_x, min_y, max_x, max_y = polygon_area_and_bounds(pts)
        return Rect(x=min_x, y=min_y, width=max(0.0, max_x - min_x), height=max(0.0, max_y - min_y))

    def area(self) -> float:
        """Return the unsigned polygon area of this path."""
        pts = self.sample_points()
        return polygon_area_and_bounds(pts)[0]

    @classmethod
    def from_polygon(
        cls, points: Sequence[tuple[float, float]], *, closed: bool = True
    ) -> VectorPath:
        """Construct a ``VectorPath`` from an ordered sequence of 2D vertices."""
        vp = cls()
        if not points:
            return vp
        vp.move_to(points[0][0], points[0][1])
        for px, py in points[1:]:
            vp.line_to(px, py)
        if closed:
            vp.close()
        return vp

    @classmethod
    def rect(cls, x: float, y: float, width: float, height: float) -> VectorPath:
        """Construct a closed rectangular ``VectorPath``."""
        return cls.from_polygon(
            [(x, y), (x + width, y), (x + width, y + height), (x, y + height)], closed=True
        )

    @classmethod
    def circle(cls, cx: float, cy: float, radius: float, *, segments: int = 48) -> VectorPath:
        """Construct a closed circular ``VectorPath`` centered at ``(cx, cy)``."""
        pts = [
            (
                cx + radius * math.cos(2.0 * math.pi * i / float(segments)),
                cy + radius * math.sin(2.0 * math.pi * i / float(segments)),
            )
            for i in range(max(8, segments))
        ]
        return cls.from_polygon(pts, closed=True)

    def _boolean_op(self, other: VectorPath, op: str, *, resolution: int = 2) -> VectorPath:
        """Execute a deterministic 2D boolean operation on two closed paths."""
        pts_a = self.sample_points()
        pts_b = other.sample_points()
        if not pts_a or not pts_b:
            return VectorPath.from_polygon(pts_a if pts_a else pts_b)
        all_pts = pts_a + pts_b
        _, min_x, min_y, max_x, max_y = polygon_area_and_bounds(all_pts)
        pad = 4.0
        ox = min_x - pad
        oy = min_y - pad
        scale = float(max(1, resolution))
        w = max(8, int(math.ceil((max_x - min_x + 2.0 * pad) * scale)))
        h = max(8, int(math.ceil((max_y - min_y + 2.0 * pad) * scale)))

        img_a = Image.new("L", (w, h), 0)
        ImageDraw.Draw(img_a).polygon(
            [((x - ox) * scale, (y - oy) * scale) for x, y in pts_a], fill=255
        )
        img_b = Image.new("L", (w, h), 0)
        ImageDraw.Draw(img_b).polygon(
            [((x - ox) * scale, (y - oy) * scale) for x, y in pts_b], fill=255
        )

        ma = np.array(img_a, dtype=np.uint8) > 0
        mb = np.array(img_b, dtype=np.uint8) > 0
        if op == "union":
            res_mask = ma | mb
        elif op == "subtract":
            res_mask = ma & (~mb)
        elif op == "intersect":
            res_mask = ma & mb
        elif op == "xor":
            res_mask = ma ^ mb
        else:
            raise ValueError(f"Unsupported boolean op: {op!r}.")

        contour = _trace_mask_contour(res_mask, ox, oy, scale)
        return VectorPath.from_polygon(contour, closed=True)

    def union(self, other: VectorPath) -> VectorPath:
        """Return the boolean union ``self | other`` as a new closed ``VectorPath``."""
        return self._boolean_op(other, "union")

    def subtract(self, other: VectorPath) -> VectorPath:
        """Return the boolean difference ``self - other`` as a new closed ``VectorPath``."""
        return self._boolean_op(other, "subtract")

    def intersect(self, other: VectorPath) -> VectorPath:
        """Return the boolean intersection ``self & other`` as a new closed ``VectorPath``."""
        return self._boolean_op(other, "intersect")

    def xor(self, other: VectorPath) -> VectorPath:
        """Return the boolean symmetric difference ``self ^ other`` as a new ``VectorPath``."""
        return self._boolean_op(other, "xor")

    def offset(self, delta: float) -> VectorPath:
        """Expand (``delta > 0``) or inset (``delta < 0``) a closed path from its centroid."""
        pts = self.sample_points()
        if len(pts) < 3:
            return VectorPath.from_polygon(pts, closed=self.is_closed)
        if pts[-1] == pts[0]:
            pts = pts[:-1]
        cx = sum(p[0] for p in pts) / float(len(pts))
        cy = sum(p[1] for p in pts) / float(len(pts))
        shifted: list[tuple[float, float]] = []
        for px, py in pts:
            dx = px - cx
            dy = py - cy
            dist = math.hypot(dx, dy)
            if dist > 1e-6:
                new_dist = max(0.5, dist + float(delta))
                scale = new_dist / dist
                shifted.append((cx + dx * scale, cy + dy * scale))
            else:
                shifted.append((px, py))
        return VectorPath.from_polygon(shifted, closed=self.is_closed)

    def to_dict(self) -> dict[str, Any]:
        """Serialize SVG path string and command list into a JSON-compatible dictionary."""
        return {
            "svg_d": self.to_svg_d(),
            "closed": self.is_closed,
            "bounds": self.bounds().to_dict(),
        }


__all__ = [
    "ConicGradient",
    "PatternFill",
    "VectorPath",
    "render_conic_gradient",
    "render_pattern_fill",
]
