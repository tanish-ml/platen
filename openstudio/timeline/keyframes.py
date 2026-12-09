"""Keyframe interpolation curves and easing functions for ``openstudio.Timeline``."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Easing(StrEnum):
    """Enumerate supported keyframe interpolation easing curves."""

    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"
    SPRING = "spring"


@dataclass(frozen=True, slots=True)
class Keyframe:
    """Represent a timed scalar animation keyframe with an easing curve.

    Parameters
    ----------
    time : float
        Timestamp in seconds relative to the clip start (must be ``>= 0.0``).
    value : float
        Target numeric property value at ``time``.
    easing : Easing or str, default=Easing.LINEAR
        Interpolation easing curve applied when transitioning into this keyframe.
    """

    time: float
    value: float
    easing: Easing | str = Easing.LINEAR

    def __post_init__(self) -> None:
        """Validate non-negative timestamp and normalize easing enum."""
        if self.time < 0.0:
            raise ValueError(f"Keyframe time must be >= 0.0, got {self.time}.")
        if not isinstance(self.easing, Easing):
            object.__setattr__(self, "easing", Easing(str(self.easing)))

    def to_dict(self) -> dict[str, Any]:
        """Serialize keyframe into a JSON-compatible dictionary."""
        return {"time": self.time, "value": self.value, "easing": str(self.easing)}


def evaluate_easing(t: float, easing: Easing | str = Easing.LINEAR) -> float:
    """Evaluate a normalized easing curve for progress ``t`` in ``[0.0, 1.0]``.

    Parameters
    ----------
    t : float
        Normalized progress clamped to ``[0.0, 1.0]``.
    easing : Easing or str, default=Easing.LINEAR
        Selected interpolation curve.

    Returns
    -------
    float
        Eased progress multiplier (may overshoot slightly for ``SPRING``).
    """
    x = max(0.0, min(1.0, float(t)))
    curve = easing if isinstance(easing, Easing) else Easing(str(easing))
    if curve == Easing.LINEAR:
        return x
    if curve == Easing.EASE_IN:
        return x * x * x
    if curve == Easing.EASE_OUT:
        inv = 1.0 - x
        return 1.0 - inv * inv * inv
    if curve == Easing.EASE_IN_OUT:
        if x < 0.5:
            return 4.0 * x * x * x
        return 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0
    # Under-damped spring curve settling to 1.0 at x=1.0
    if x == 0.0 or x == 1.0:
        return x
    return 1.0 - math.exp(-6.0 * x) * math.cos(2.5 * math.pi * x)


def interpolate_keyframes(
    keyframes: Sequence[Keyframe],
    t: float,
    *,
    default: float = 0.0,
) -> float:
    """Interpolate a property value at local clip time ``t`` across sorted ``keyframes``.

    Parameters
    ----------
    keyframes : Sequence[Keyframe]
        Keyframes defining the animation curve.
    t : float
        Local evaluation timestamp in seconds.
    default : float, default=0.0
        Fallback value returned when ``keyframes`` is empty.

    Returns
    -------
    float
        Interpolated scalar value at timestamp ``t``.
    """
    if not keyframes:
        return default
    ordered = sorted(keyframes, key=lambda kf: kf.time)
    if t <= ordered[0].time:
        return ordered[0].value
    if t >= ordered[-1].time:
        return ordered[-1].value
    for idx in range(len(ordered) - 1):
        kf_a = ordered[idx]
        kf_b = ordered[idx + 1]
        if kf_a.time <= t <= kf_b.time:
            span = kf_b.time - kf_a.time
            if span <= 1e-9:
                return kf_b.value
            progress = (t - kf_a.time) / span
            eased = evaluate_easing(progress, kf_b.easing)
            return kf_a.value + (kf_b.value - kf_a.value) * eased
    return ordered[-1].value


__all__ = ["Easing", "Keyframe", "evaluate_easing", "interpolate_keyframes"]
