# Contributing to OpenStudio (`openstudio-ai`)

Thank you for contributing to **OpenStudio**! This project enforces strict headless isolation, static typing, NumPy docstrings, and automated schema synchronization so frontier LLMs can reliably control every public API.

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,desktop]"
.\.venv\Scripts\openstudio.exe doctor
```

## Mandatory Engineering Standards

1. **Strict Headless Isolation:** Never import `PySide6` or any GUI toolkit inside `openstudio/`. GUI observer/co-editor code lives strictly in `desktop_app/`.
2. **Static Typing:** Every module must begin with `from __future__ import annotations` and pass `mypy --strict openstudio`.
3. **NumPy Docstrings:** Every public class, method, and function must include a NumPy-style docstring (`Summary`, `Parameters`, `Returns`, `Raises`). Our JSON schema generator parses these docstrings directly for LLM tool definitions.
4. **Formatting & Linting:** 100-character line limit enforced via `ruff check .` and `ruff format --check .`.
5. **Schema Sync:** Whenever you add or change public signatures on `Canvas`, `Document`, or `Timeline`, regenerate schemas via `python -m agent_kit.generate_schemas` and verify with `--verify`.

## Pull Request Verification Checklist

Run all gates before opening a PR (all must exit `0`):

```powershell
$env:QT_QPA_PLATFORM="offscreen"
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
.\.venv\Scripts\python.exe -m agent_kit.generate_schemas --verify
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe -c "import sys, openstudio; assert 'PySide6' not in sys.modules"
```
