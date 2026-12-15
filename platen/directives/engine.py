"""Task-aware Design Directives engine with strict User > Custom > Built-in precedence."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

_DEFAULTS_DIR: Path = Path(__file__).resolve().parent / "defaults"
_DEFAULT_CUSTOM_DIR: Path = Path.home() / ".openstudio" / "directives"

PRECEDENCE_RULE: str = (
    "PRECEDENCE: User Prompt > User Custom Directive (~/.openstudio/directives/) > "
    "Built-in Default. Apply directive rules ONLY for details left unspecified by the user."
)


@dataclass(frozen=True, slots=True)
class DesignDirective:
    """Resolved art-direction brief for a creative task type."""

    task_type: str
    source: str
    content: str
    rules: tuple[str, ...]
    precedence_note: str = PRECEDENCE_RULE
    path: str | None = None
    user_overrides: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize directive metadata and rules for MCP / Local AI system prompt injection."""
        return {
            "task_type": self.task_type,
            "source": self.source,
            "precedence_note": self.precedence_note,
            "rules": list(self.rules),
            "content": self.content,
            "path": self.path,
            "user_overrides": dict(self.user_overrides or {}),
        }


def _parse_rules(markdown: str) -> tuple[str, ...]:
    rules: list[str] = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if line.startswith(("- ", "* ")):
            rules.append(line[2:].strip())
    return tuple(rules)


class DirectiveEngine:
    """Resolve, inspect, and persist task-aware Design Directives.

    Parameters
    ----------
    custom_dir : Path or None, default=None
        Directory storing user custom directives; defaults to ``~/.openstudio/directives/``.
    defaults_dir : Path or None, default=None
        Directory storing built-in default directives.
    """

    def __init__(
        self,
        *,
        custom_dir: Path | None = None,
        defaults_dir: Path | None = None,
    ) -> None:
        self._custom_dir = (
            custom_dir.resolve() if custom_dir is not None else _DEFAULT_CUSTOM_DIR.resolve()
        )
        self._defaults_dir = (
            defaults_dir.resolve() if defaults_dir is not None else _DEFAULTS_DIR.resolve()
        )

    @property
    def custom_dir(self) -> Path:
        """Return the user custom directives directory."""
        return self._custom_dir

    def list_task_types(self) -> tuple[str, ...]:
        """Return sorted available directive task types across built-in and custom dirs."""
        names: set[str] = set()
        if self._defaults_dir.is_dir():
            names.update(p.stem for p in self._defaults_dir.glob("*.md"))
        if self._custom_dir.is_dir():
            names.update(p.stem for p in self._custom_dir.glob("*.md"))
        return tuple(sorted(names))

    def get_design_brief(
        self,
        task_type: str = "poster",
        *,
        user_overrides: dict[str, str] | None = None,
    ) -> DesignDirective:
        """Resolve a directive enforcing ``User Prompt > Custom Directive > Built-in Default``."""
        key = task_type.strip().lower().replace("-", "_").replace(" ", "_")
        custom_file = self._custom_dir / f"{key}.md"
        default_file = self._defaults_dir / f"{key}.md"

        if custom_file.is_file():
            content = custom_file.read_text(encoding="utf-8").strip()
            source = "user_custom"
            path_str: str | None = str(custom_file)
        elif default_file.is_file():
            content = default_file.read_text(encoding="utf-8").strip()
            source = "builtin_default"
            path_str = str(default_file)
        else:
            available = ", ".join(self.list_task_types())
            raise ValueError(
                f"Unknown directive task_type {task_type!r}; available: [{available}]."
            )

        overrides = dict(user_overrides or {})
        if overrides:
            override_lines = [f"- User Prompt Override ({k}): {v}" for k, v in overrides.items()]
            content = "\n".join(override_lines) + "\n" + content
            source = f"user_prompt+{source}"

        return DesignDirective(
            task_type=key,
            source=source,
            content=content,
            rules=_parse_rules(content),
            precedence_note=PRECEDENCE_RULE,
            path=path_str,
            user_overrides=overrides or None,
        )

    def list_directives(self) -> list[DesignDirective]:
        """Return resolved directives for every registered task type."""
        return [self.get_design_brief(t) for t in self.list_task_types()]

    def save_custom_directive(self, task_type: str, content: str) -> Path:
        """Persist a custom user directive under ``~/.openstudio/directives/<task_type>.md``."""
        key = task_type.strip().lower().replace("-", "_").replace(" ", "_")
        self._custom_dir.mkdir(parents=True, exist_ok=True)
        target = self._custom_dir / f"{key}.md"
        target.write_text(content.strip() + "\n", encoding="utf-8")
        return target

    def delete_custom_directive(self, task_type: str) -> bool:
        """Remove a custom user directive so resolution reverts to the built-in default."""
        key = task_type.strip().lower().replace("-", "_").replace(" ", "_")
        target = self._custom_dir / f"{key}.md"
        if not target.is_file():
            return False
        target.unlink()
        return True


def get_design_brief(
    task_type: str = "poster",
    *,
    user_overrides: dict[str, str] | None = None,
    custom_dir: Path | None = None,
) -> DesignDirective:
    """Resolve a task-aware Design Directive using the default ``DirectiveEngine``."""
    return DirectiveEngine(custom_dir=custom_dir).get_design_brief(
        task_type, user_overrides=user_overrides
    )


__all__ = [
    "PRECEDENCE_RULE",
    "DesignDirective",
    "DirectiveEngine",
    "get_design_brief",
]
