"""Agent self-repair evaluation suite verifying actionable compiler-style exceptions."""

from __future__ import annotations


def test_self_repair_stub_imports() -> None:
    """Verify that self-repair exception types are importable from top-level ``openstudio``."""
    from openstudio import (
        ContrastError,
        InvalidTransactionError,
        LayerNotFoundError,
        LayerOverlapError,
        LayoutOverflowError,
        SpatialBoundsError,
    )

    assert issubclass(SpatialBoundsError, Exception)
    assert issubclass(LayerOverlapError, Exception)
    assert issubclass(ContrastError, Exception)
    assert issubclass(LayoutOverflowError, Exception)
    assert issubclass(LayerNotFoundError, Exception)
    assert issubclass(InvalidTransactionError, Exception)
