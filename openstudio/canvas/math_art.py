"""AST-sandboxed pure-math evaluator and procedural drawing algorithms."""

from __future__ import annotations

import ast
import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

from openstudio.core.geometry import Rect

_SAFE_SCALAR_FUNCS: dict[str, Any] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "exp": math.exp,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
    "atan2": math.atan2,
    "floor": math.floor,
    "ceil": math.ceil,
    "min": min,
    "max": max,
}

_SAFE_ARRAY_FUNCS: dict[str, Any] = {
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "exp": np.exp,
    "log": np.log,
    "sqrt": np.sqrt,
    "abs": np.abs,
    "atan2": np.arctan2,
    "floor": np.floor,
    "ceil": np.ceil,
    "min": np.minimum,
    "max": np.maximum,
}

_SAFE_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


class SafeMathExpr:
    """AST-whitelisted mathematical expression evaluator (zero ``eval()`` usage).

    Supports arithmetic operators (``+``, ``-``, ``*``, ``/``, ``**``, ``%``),
    mathematical constants (``pi``, ``e``, ``tau``), and safe math functions
    (``sin``, ``cos``, ``tan``, ``exp``, ``log``, ``sqrt``, ``abs``, ``atan2``,
    ``floor``, ``ceil``, ``min``, ``max``).

    Parameters
    ----------
    expr : str
        Mathematical expression string (for example ``"sin(3 * t) * cos(2 * t)"``).
    """

    def __init__(self, expr: str) -> None:
        self._expr = expr.strip()
        if not self._expr:
            raise ValueError("SafeMathExpr expression cannot be empty.")
        tree = ast.parse(self._expr, mode="eval")
        self._validate_node(tree.body)
        self._root = tree.body

    @property
    def expr(self) -> str:
        """Return the original mathematical expression string."""
        return self._expr

    def _validate_node(self, node: ast.AST) -> None:
        allowed_fn = ", ".join(sorted(_SAFE_SCALAR_FUNCS.keys()))
        allowed_const = ", ".join(sorted(_SAFE_CONSTANTS.keys()))
        hint = (
            f"Allowed functions: [{allowed_fn}]; constants: [{allowed_const}]; "
            "operators: + - * / ** % (example: 'sin(3*t) + 0.5*cos(2*t)')."
        )
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
                raise ValueError(f"Unsupported constant {node.value!r} in SafeMathExpr. {hint}")
            return
        if isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError(
                    f"Private identifier {node.id!r} disallowed in SafeMathExpr. {hint}"
                )
            return
        if isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.UAdd, ast.USub)):
                raise ValueError(
                    f"Unsupported unary operator {type(node.op).__name__} in SafeMathExpr. {hint}"
                )
            self._validate_node(node.operand)
            return
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
                raise ValueError(
                    f"Unsupported binary operator {type(node.op).__name__} in SafeMathExpr. {hint}"
                )
            self._validate_node(node.left)
            self._validate_node(node.right)
            return
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_SCALAR_FUNCS:
                raise ValueError(
                    f"Disallowed function call in SafeMathExpr: {ast.dump(node.func)}. {hint}"
                )
            if node.keywords:
                raise ValueError(f"Keyword arguments are not supported in SafeMathExpr. {hint}")
            for arg in node.args:
                self._validate_node(arg)
            return
        raise ValueError(f"Disallowed AST node {type(node).__name__} in SafeMathExpr. {hint}")

    def _eval_node(
        self,
        node: ast.AST,
        env: Mapping[str, Any],
        funcs: Mapping[str, Any],
    ) -> Any:
        if isinstance(node, ast.Constant):
            return float(node.value) if isinstance(node.value, (int, float)) else 0.0
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            if node.id in _SAFE_CONSTANTS:
                return _SAFE_CONSTANTS[node.id]
            raise ValueError(f"Unknown variable {node.id!r} in SafeMathExpr {self._expr!r}.")
        if isinstance(node, ast.UnaryOp):
            val = self._eval_node(node.operand, env, funcs)
            return -val if isinstance(node.op, ast.USub) else +val
        if isinstance(node, ast.BinOp):
            left = self._eval_node(node.left, env, funcs)
            right = self._eval_node(node.right, env, funcs)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                return left**right
            if isinstance(node.op, ast.Mod):
                return left % right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = funcs[node.func.id]
            args = [self._eval_node(arg, env, funcs) for arg in node.args]
            return fn(*args)
        raise ValueError(f"Failed to evaluate node {type(node).__name__}.")

    def evaluate(self, **variables: float) -> float:
        """Evaluate the expression for scalar float ``variables``."""
        return float(self._eval_node(self._root, variables, _SAFE_SCALAR_FUNCS))

    def evaluate_array(self, **variables: Any) -> NDArray[np.float64]:
        """Evaluate the expression vectorized over NumPy array ``variables``."""
        raw = self._eval_node(self._root, variables, _SAFE_ARRAY_FUNCS)
        return np.asarray(raw, dtype=np.float64)


def extract_marching_squares_segments(
    field: NDArray[np.float64],
    xs: NDArray[np.float64],
    ys: NDArray[np.float64],
    level: float = 0.0,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Extract level-set ``f(x, y) = level`` line segments via Marching Squares."""
    ny, nx = field.shape
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def _interp(p0: float, p1: float, v0: float, v1: float) -> float:
        dv = v1 - v0
        if abs(dv) < 1e-12:
            return 0.5 * (p0 + p1)
        t = (level - v0) / dv
        return p0 + max(0.0, min(1.0, t)) * (p1 - p0)

    for j in range(ny - 1):
        y0, y1 = float(ys[j]), float(ys[j + 1])
        for i in range(nx - 1):
            x0, x1 = float(xs[i]), float(xs[i + 1])
            v00 = float(field[j, i])
            v10 = float(field[j, i + 1])
            v11 = float(field[j + 1, i + 1])
            v01 = float(field[j + 1, i])
            crossings: list[tuple[float, float]] = []
            if (v00 < level) != (v10 < level):
                crossings.append((_interp(x0, x1, v00, v10), y0))
            if (v10 < level) != (v11 < level):
                crossings.append((x1, _interp(y0, y1, v10, v11)))
            if (v01 < level) != (v11 < level):
                crossings.append((_interp(x0, x1, v01, v11), y1))
            if (v00 < level) != (v01 < level):
                crossings.append((x0, _interp(y0, y1, v00, v01)))
            if len(crossings) == 2:
                segments.append((crossings[0], crossings[1]))
            elif len(crossings) == 4:
                segments.append((crossings[0], crossings[1]))
                segments.append((crossings[2], crossings[3]))
    return segments


def expand_lsystem(axiom: str, rules: Mapping[str, str], iterations: int) -> str:
    """Expand a Lindenmayer system (L-system) string for ``iterations`` generations."""
    state = axiom
    for _ in range(max(0, int(iterations))):
        state = "".join(rules.get(ch, ch) for ch in state)
    return state


def lsystem_to_polylines(
    instructions: str,
    *,
    start: tuple[float, float],
    step: float = 12.0,
    angle_deg: float = 25.0,
    initial_angle_deg: float = -90.0,
) -> list[list[tuple[float, float]]]:
    """Interpret turtle graphics L-system commands (``F``, ``+``, ``-``, ``[``, ``]``)."""
    x, y = float(start[0]), float(start[1])
    heading = math.radians(initial_angle_deg)
    turn = math.radians(angle_deg)
    stack: list[tuple[float, float, float]] = []
    polylines: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = [(x, y)]

    for ch in instructions:
        if ch in {"F", "G"}:
            x += step * math.cos(heading)
            y += step * math.sin(heading)
            current.append((x, y))
        elif ch == "+":
            heading += turn
        elif ch == "-":
            heading -= turn
        elif ch == "[":
            stack.append((x, y, heading))
        elif ch == "]" and stack:
            if len(current) >= 2:
                polylines.append(current)
            x, y, heading = stack.pop()
            current = [(x, y)]
    if len(current) >= 2:
        polylines.append(current)
    return polylines


def _clip_polygon_halfplane(
    poly: Sequence[tuple[float, float]],
    px: float,
    py: float,
    nx: float,
    ny: float,
) -> list[tuple[float, float]]:
    """Clip a 2D convex polygon against half-plane ``(x - px)*nx + (y - py)*ny <= 0``."""
    if not poly:
        return []
    out: list[tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        da = (a[0] - px) * nx + (a[1] - py) * ny
        db = (b[0] - px) * nx + (b[1] - py) * ny
        if da <= 0.0:
            out.append(a)
        if (da <= 0.0) != (db <= 0.0):
            denom = da - db
            t = da / denom if abs(denom) > 1e-12 else 0.5
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def compute_voronoi_cells(
    seeds: Sequence[tuple[float, float]],
    bounds: Rect,
) -> list[list[tuple[float, float]]]:
    """Compute exact clipped convex Voronoi polygons for ``seeds`` inside ``bounds``."""
    base_poly = [
        (bounds.left, bounds.top),
        (bounds.right, bounds.top),
        (bounds.right, bounds.bottom),
        (bounds.left, bounds.bottom),
    ]
    cells: list[list[tuple[float, float]]] = []
    for idx, (sx, sy) in enumerate(seeds):
        poly = list(base_poly)
        for jdx, (ox, oy) in enumerate(seeds):
            if idx == jdx:
                continue
            mx = 0.5 * (sx + ox)
            my = 0.5 * (sy + oy)
            poly = _clip_polygon_halfplane(poly, mx, my, ox - sx, oy - sy)
            if len(poly) < 3:
                break
        if len(poly) >= 3:
            cells.append(poly)
    return cells


__all__ = [
    "SafeMathExpr",
    "compute_voronoi_cells",
    "expand_lsystem",
    "extract_marching_squares_segments",
    "lsystem_to_polylines",
]
