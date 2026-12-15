"""Deterministic analytical spring physics and cubic-bezier easing curves."""

from __future__ import annotations

import math
from collections.abc import Callable

EasingFn = Callable[[float], float]


def spring(
    t: float,
    *,
    stiffness: float = 180.0,
    damping: float = 18.0,
    mass: float = 1.0,
) -> float:
    """Evaluate a deterministic closed-form damped harmonic spring at normalized ``t in [0, 1]``.

    Parameters
    ----------
    t : float
        Normalized progress in ``[0.0, 1.0]``.
    stiffness : float, default=180.0
        Spring constant ``k > 0``.
    damping : float, default=18.0
        Viscous damping coefficient ``c >= 0``.
    mass : float, default=1.0
        Mass ``m > 0``.

    Returns
    -------
    float
        Spring displacement starting at ``0.0`` (``t <= 0``) and converging to ``1.0`` (``t >= 1``).
    """
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    k = max(1e-3, float(stiffness))
    m = max(1e-3, float(mass))
    c = max(0.0, float(damping))
    omega0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    # Map normalized t in [0, 1] onto a physical 1.2s settling horizon for natural feel.
    tau = float(t) * 1.2

    if zeta < 1.0 - 1e-6:
        omega_d = omega0 * math.sqrt(1.0 - zeta * zeta)
        envelope = math.exp(-zeta * omega0 * tau)
        val = 1.0 - envelope * (
            math.cos(omega_d * tau) + (zeta * omega0 / omega_d) * math.sin(omega_d * tau)
        )
    elif abs(zeta - 1.0) <= 1e-6:
        envelope = math.exp(-omega0 * tau)
        val = 1.0 - envelope * (1.0 + omega0 * tau)
    else:
        s = math.sqrt(zeta * zeta - 1.0)
        r1 = -omega0 * (zeta - s)
        r2 = -omega0 * (zeta + s)
        c2 = r1 / (r1 - r2)
        c1 = 1.0 - c2
        val = 1.0 - (c1 * math.exp(r1 * tau) + c2 * math.exp(r2 * tau))
    return float(val)


def cubic_bezier(t: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Evaluate a CSS ``cubic-bezier(x1, y1, x2, y2)`` curve deterministically at ``t``."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    def _sample(a1: float, a2: float, u: float) -> float:
        return ((1.0 - 3.0 * a2 + 3.0 * a1) * u + (3.0 * a2 - 6.0 * a1)) * u * u + 3.0 * a1 * u

    lo, hi = 0.0, 1.0
    u = float(t)
    for _ in range(24):
        mid = 0.5 * (lo + hi)
        x = _sample(x1, x2, mid)
        if abs(x - t) < 1e-6:
            u = mid
            break
        if x < t:
            lo = mid
        else:
            hi = mid
        u = mid
    return _sample(y1, y2, u)


def ease_out_expo(t: float) -> float:
    """Exponential ease-out curve snapping rapidly into place."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 - math.pow(2.0, -10.0 * t)


def ease_out_quint(t: float) -> float:
    """Smooth quintic ease-out deceleration curve."""
    c = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - c) ** 5


def overshoot(t: float) -> float:
    """Snappy ease-out curve with subtle editorial overshoot."""
    return cubic_bezier(t, 0.34, 1.56, 0.64, 1.0)


NAMED_EASINGS: dict[str, EasingFn] = {
    "linear": lambda t: max(0.0, min(1.0, float(t))),
    "spring": spring,
    "ease_out_expo": ease_out_expo,
    "ease_out_quint": ease_out_quint,
    "overshoot": overshoot,
    "ease_in_out": lambda t: cubic_bezier(t, 0.42, 0.0, 0.58, 1.0),
    "ease_out": lambda t: cubic_bezier(t, 0.16, 1.0, 0.3, 1.0),
}


def resolve_easing(easing: str | EasingFn) -> EasingFn:
    """Resolve an easing name or callable into a deterministic ``EasingFn``."""
    if callable(easing):
        return easing
    key = easing.strip().lower()
    if key not in NAMED_EASINGS:
        raise ValueError(f"Unknown easing {easing!r}; available: {sorted(NAMED_EASINGS)}")
    return NAMED_EASINGS[key]


__all__ = [
    "NAMED_EASINGS",
    "EasingFn",
    "cubic_bezier",
    "ease_out_expo",
    "ease_out_quint",
    "overshoot",
    "resolve_easing",
    "spring",
]
