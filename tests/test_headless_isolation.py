"""Headless isolation verification ensuring ``openstudio`` never imports ``PySide6``."""

from __future__ import annotations

import ast
from pathlib import Path


def test_openstudio_package_contains_zero_pyside6_imports() -> None:
    """Scan every ``.py`` module under ``openstudio/`` and forbid ``PySide6`` imports."""
    package_root = Path(__file__).resolve().parents[1] / "openstudio"
    py_files = sorted(package_root.rglob("*.py"))
    assert py_files, "Expected openstudio/ to contain Python modules."

    for py_path in py_files:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("PySide6"), (
                        f"Forbidden GUI import {alias.name!r} in {py_path}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                assert not node.module.startswith("PySide6"), (
                    f"Forbidden GUI import {node.module!r} in {py_path}"
                )


def test_import_openstudio_does_not_load_pyside6() -> None:
    """Importing ``openstudio`` in a fresh interpreter must leave PySide6 unloaded."""
    import subprocess
    import sys

    code = "import sys, openstudio; sys.exit(1 if 'PySide6' in sys.modules else 0)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
