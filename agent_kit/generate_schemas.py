"""Introspect OpenStudio typed signatures and NumPy docstrings into JSON API schemas."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def parse_numpy_docstring(docstring: str | None) -> dict[str, Any]:
    """Parse a NumPy-formatted docstring into structured summary and section payloads.

    Parameters
    ----------
    docstring : str or None
        Raw ``__doc__`` string extracted from a Python class, method, or function.

    Returns
    -------
    dict[str, Any]
        Dictionary containing ``summary``, ``parameters``, ``returns``, ``raises``,
        and ``examples`` entries.
    """
    raise NotImplementedError("Phase 0 stub: parse_numpy_docstring is implemented in Phase 5.")


def generate_class_schema(target_cls: type[Any]) -> dict[str, Any]:
    """Generate a JSON-serializable tool/API schema for an OpenStudio public class.

    Parameters
    ----------
    target_cls : type[Any]
        Public SDK class to introspect (for example ``Canvas`` or ``Document``).

    Returns
    -------
    dict[str, Any]
        Structured JSON schema mapping constructor and public method signatures.
    """
    raise NotImplementedError("Phase 0 stub: generate_class_schema is implemented in Phase 5.")


def export_api_schemas(output_dir: str | Path | None = None) -> dict[str, Path]:
    """Generate and write ``canvas_api.json`` and ``document_api.json`` to disk.

    Parameters
    ----------
    output_dir : str or Path or None, default=None
        Target directory for JSON schema artifacts; defaults to ``agent_kit/schemas``.

    Returns
    -------
    dict[str, Path]
        Mapping from schema identifier (``"canvas"``, ``"document"``) to written ``Path``.
    """
    raise NotImplementedError("Phase 0 stub: export_api_schemas is implemented in Phase 5.")


__all__ = ["export_api_schemas", "generate_class_schema", "parse_numpy_docstring"]
