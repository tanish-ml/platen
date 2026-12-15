"""Backward-compatible deprecation shim forwarding ``openstudio`` imports to ``platen``."""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import warnings
from types import ModuleType
from typing import Any

import platen as _platen

warnings.warn(
    "The 'openstudio' package name is deprecated in v4.0; import 'platen' instead.",
    DeprecationWarning,
    stacklevel=2,
)


class _AliasLoader(importlib.abc.Loader):
    """Return the already-imported ``platen.*`` module for ``openstudio.*``."""

    def __init__(self, target_module: ModuleType) -> None:
        self._target = target_module

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:
        sys.modules[spec.name] = self._target
        return self._target

    def exec_module(self, module: ModuleType) -> None:
        return None


class _OpenStudioAliasFinder(importlib.abc.MetaPathFinder):
    """Forward ``openstudio.*`` submodule imports transparently to ``platen.*``."""

    def find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        del path, target
        if not fullname.startswith("openstudio."):
            return None
        platen_name = "platen." + fullname[len("openstudio.") :]
        try:
            mod = importlib.import_module(platen_name)
        except ImportError:
            return None
        return importlib.util.spec_from_loader(
            fullname,
            _AliasLoader(mod),
            is_package=hasattr(mod, "__path__"),
        )


if not any(isinstance(f, _OpenStudioAliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _OpenStudioAliasFinder())


def __getattr__(name: str) -> Any:
    """Forward attribute lookups from ``openstudio`` to ``platen``."""
    return getattr(_platen, name)


def __dir__() -> list[str]:
    """Return ``dir(platen)`` for interactive introspection."""
    return dir(_platen)


__all__ = list(getattr(_platen, "__all__", []))
