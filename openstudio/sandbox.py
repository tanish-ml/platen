"""AST-validated, path-jailed, timeout-enforced Python execution sandbox for MCP scripts."""

from __future__ import annotations

import ast
import builtins
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openstudio.core.errors import SandboxSecurityError

_BANNED_MODULES: frozenset[str] = frozenset(
    {
        "subprocess",
        "shutil",
        "socket",
        "ctypes",
        "importlib",
        "os",
        "sys",
        "pty",
        "fcntl",
        "signal",
        "multiprocessing",
        "urllib",
        "http",
        "requests",
        "ftplib",
        "smtplib",
        "webbrowser",
        "winreg",
    }
)

_BANNED_BUILTINS: frozenset[str] = frozenset(
    {"eval", "exec", "compile", "__import__", "breakpoint", "input", "globals", "locals"}
)

_BANNED_DUNDER_ATTRS: frozenset[str] = frozenset(
    {"__subclasses__", "__globals__", "__builtins__", "__code__", "__import__", "__loader__"}
)

SCIENTIFIC_WHITELIST: frozenset[str] = frozenset({"numpy", "pandas", "scipy", "sklearn"})


@dataclass(frozen=True, slots=True)
class SandboxPolicy:
    """Configure filesystem jail roots, wall-clock timeout, and memory limits for MCP execution.

    Parameters
    ----------
    allowed_root : Path
        Primary filesystem directory where sandboxed file reads/writes are permitted.
    extra_allowed_roots : tuple[Path, ...], default=()
        Additional permitted directories (for example ``agent_kit/``).
    timeout_seconds : float, default=15.0
        Maximum wall-clock execution time before aborting with ``SandboxSecurityError``.
    max_memory_mb : int, default=512
        Advisory memory limit in megabytes for sandboxed execution.
    """

    allowed_root: Path
    extra_allowed_roots: tuple[Path, ...] = field(default_factory=tuple)
    timeout_seconds: float = 15.0
    max_memory_mb: int = 512

    def __post_init__(self) -> None:
        """Validate positive timeout and memory bounds."""
        if self.timeout_seconds <= 0.0:
            raise ValueError(f"timeout_seconds must be > 0.0, got {self.timeout_seconds}.")
        if self.max_memory_mb <= 0:
            raise ValueError(f"max_memory_mb must be > 0, got {self.max_memory_mb}.")

    def resolved_roots(self) -> tuple[Path, ...]:
        """Return all resolved permitted directory roots."""
        return (self.allowed_root.resolve(), *(p.resolve() for p in self.extra_allowed_roots))

    def is_path_allowed(self, target: str | Path) -> bool:
        """Return ``True`` when ``target`` resolves inside one of the permitted sandbox roots."""
        raw = Path(target)
        candidate = raw.resolve() if raw.is_absolute() else (self.allowed_root / raw).resolve()
        for root in self.resolved_roots():
            try:
                candidate.relative_to(root)
                return True
            except ValueError:
                continue
        return False


class SafeScriptExecutor:
    """Validate Python AST safety and execute scripts under path-jailed timeout control.

    Parameters
    ----------
    policy : SandboxPolicy
        Security policy defining allowed roots and timeout bounds.
    """

    def __init__(self, policy: SandboxPolicy) -> None:
        self._policy = policy

    @property
    def policy(self) -> SandboxPolicy:
        """Return the active ``SandboxPolicy``."""
        return self._policy

    def validate_ast(self, code: str) -> ast.Module:
        """Parse ``code`` and reject banned imports, dynamic eval/exec, and dunder escapes.

        Parameters
        ----------
        code : str
            Python source code submitted for execution.

        Returns
        -------
        ast.Module
            Verified Python AST module ready for compilation.

        Raises
        ------
        SandboxSecurityError
            Raised (``OS-E601``) with line number and remediation on any disallowed construct.
        """
        tree = ast.parse(code, filename="<openstudio_sandbox>", mode="exec")
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".", 1)[0]
                    if root_mod in _BANNED_MODULES:
                        raise SandboxSecurityError(
                            f"Blocked import {alias.name!r} on line {node.lineno}.",
                            remediation=(
                                "Remove system/network imports and use the pre-imported "
                                "OpenStudio SDK objects (Canvas, Document, Timeline, Path)."
                            ),
                            details={"line": node.lineno, "module": alias.name},
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or "").split(".", 1)[0]
                if mod in _BANNED_MODULES:
                    raise SandboxSecurityError(
                        f"Blocked from-import {node.module!r} on line {node.lineno}.",
                        remediation=(
                            "Remove system/network imports and use OpenStudio SDK primitives."
                        ),
                        details={"line": node.lineno, "module": node.module},
                    )
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in _BANNED_BUILTINS:
                    raise SandboxSecurityError(
                        f"Blocked builtin call {node.func.id!r} on line {node.lineno}.",
                        remediation=(
                            f"Do not call {node.func.id}(); write direct OpenStudio Python code."
                        ),
                        details={"line": node.lineno, "symbol": node.func.id},
                    )
                if isinstance(node.func, ast.Attribute) and node.func.attr in {"system", "popen"}:
                    raise SandboxSecurityError(
                        f"Blocked shell call '.{node.func.attr}()' on line {node.lineno}.",
                        remediation="Shell execution is disabled inside the OpenStudio sandbox.",
                        details={"line": node.lineno, "symbol": node.func.attr},
                    )
            elif isinstance(node, ast.Attribute) and node.attr in _BANNED_DUNDER_ATTRS:
                raise SandboxSecurityError(
                    f"Blocked attribute access {node.attr!r} on line {node.lineno}.",
                    remediation="Avoid reflection/dunder escapes inside sandboxed scripts.",
                    details={"line": node.lineno, "symbol": node.attr},
                )
        return tree

    def _make_safe_open(self) -> Any:
        policy = self._policy

        def _safe_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
            if not isinstance(file, (str, Path)):
                raise SandboxSecurityError(
                    "File descriptor integer opens are not permitted in sandboxed scripts.",
                    remediation="Pass a relative path inside workspace/ to open().",
                    details={"file": repr(file)},
                )
            if not policy.is_path_allowed(file):
                raise SandboxSecurityError(
                    f"Path {str(file)!r} escapes allowed sandbox root "
                    f"{str(policy.allowed_root)!r}.",
                    remediation="Read and write files strictly inside workspace/ or agent_kit/.",
                    details={"path": str(file), "allowed_root": str(policy.allowed_root)},
                )
            raw = Path(file)
            resolved = raw.resolve() if raw.is_absolute() else (policy.allowed_root / raw).resolve()
            return builtins.open(resolved, mode, *args, **kwargs)

        return _safe_open

    def _make_safe_builtins(self) -> dict[str, Any]:
        safe = {
            name: getattr(builtins, name)
            for name in dir(builtins)
            if name not in _BANNED_BUILTINS and name != "open"
        }
        safe["open"] = self._make_safe_open()
        safe["__import__"] = self._make_safe_import()
        return safe

    def _make_safe_import(self) -> Any:
        def _safe_import(
            name: str,
            globals_dict: Any = None,
            locals_dict: Any = None,
            fromlist: tuple[str, ...] = (),
            level: int = 0,
        ) -> Any:
            root_mod = name.split(".", 1)[0]
            if root_mod in _BANNED_MODULES:
                raise SandboxSecurityError(
                    f"Blocked runtime import {name!r}.",
                    remediation="Use pre-imported OpenStudio SDK classes instead.",
                    details={"module": name},
                )
            return builtins.__import__(name, globals_dict, locals_dict, fromlist, level)

        return _safe_import

    def execute(self, code: str, namespace: dict[str, Any]) -> None:
        """Validate and execute ``code`` inside ``namespace`` with wall-clock timeout enforcement.

        Parameters
        ----------
        code : str
            Python source code to execute.
        namespace : dict[str, Any]
            Execution globals/locals dictionary.

        Raises
        ------
        SandboxSecurityError
            Raised on AST policy violations, path traversal, or timeout expiration.
        """
        tree = self.validate_ast(code)
        compiled = compile(tree, "<openstudio_sandbox>", "exec")
        namespace["__builtins__"] = self._make_safe_builtins()

        error_box: list[BaseException] = []

        def _worker() -> None:
            try:
                exec(compiled, namespace)  # noqa: S102
            except BaseException as exc:  # noqa: BLE001
                error_box.append(exc)

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        thread.join(timeout=self._policy.timeout_seconds)
        if thread.is_alive():
            raise SandboxSecurityError(
                "Script execution exceeded sandbox timeout of "
                f"{self._policy.timeout_seconds:.1f}s.",
                remediation=(
                    "Reduce frame counts, loop iterations, or image dimensions so the script "
                    f"completes within {self._policy.timeout_seconds:.1f}s."
                ),
                details={"timeout_seconds": self._policy.timeout_seconds},
            )
        if error_box:
            raise error_box[0]


__all__ = ["SafeScriptExecutor", "SandboxPolicy"]
