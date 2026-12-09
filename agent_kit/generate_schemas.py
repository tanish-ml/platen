"""Introspect OpenStudio typed signatures and NumPy docstrings into JSON API schemas."""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path
from typing import Any

from openstudio import (
    Anchor,
    AnimatedChartClip,
    AnimatedCounterClip,
    ArrowHead,
    AudioClip,
    AudioCue,
    AudioTrack,
    BlendMode,
    BrandTheme,
    BulletList,
    Callout,
    Camera2D,
    Canvas,
    CanvasEmbed,
    Caption,
    Chart,
    Clip,
    ColorAdjustment,
    Divider,
    Document,
    DropShadow,
    Easing,
    FlexContainer,
    FontStyle,
    Footnote,
    Grid,
    GroupLayer,
    Heading,
    ImageLayer,
    Keyframe,
    LayerFilter,
    LinearGradient,
    MetricStrip,
    Padding,
    Page,
    PageBreak,
    PageSize,
    Paragraph,
    PathLayer,
    RadialGradient,
    Rect,
    RichTextLayer,
    Session,
    ShapeLayer,
    Spacer,
    Table,
    TableOfContents,
    TextLayer,
    TextSpan,
    Timeline,
    Track,
    Transition,
)

_KNOWN_SECTIONS: frozenset[str] = frozenset(
    {"Parameters", "Returns", "Yields", "Raises", "Examples", "Notes"}
)


def _parse_section_items(lines: list[str]) -> list[dict[str, str]]:
    """Parse indented NumPy parameter/return/raises entries from section body lines."""
    items: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    desc_lines: list[str] = []

    def _flush() -> None:
        nonlocal current, desc_lines
        if current is not None:
            current["description"] = " ".join(line.strip() for line in desc_lines if line.strip())
            items.append(current)
            current = None
            desc_lines = []

    for line in lines:
        if not line.strip():
            continue
        if not line.startswith((" ", "\t")):
            _flush()
            if ":" in line:
                name_part, type_part = line.split(":", 1)
                current = {"name": name_part.strip(), "type": type_part.strip(), "description": ""}
            else:
                current = {"name": line.strip(), "type": "", "description": ""}
        else:
            desc_lines.append(line)
    _flush()
    return items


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
    if not docstring:
        return {"summary": "", "parameters": [], "returns": [], "raises": [], "examples": []}

    cleaned = inspect.cleandoc(docstring)
    lines = cleaned.splitlines()
    sections: dict[str, list[str]] = {"Summary": []}
    current_section = "Summary"

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if (
            idx + 1 < len(lines)
            and line.strip() in _KNOWN_SECTIONS
            and set(lines[idx + 1].strip()) == {"-"}
            and len(lines[idx + 1].strip()) >= 3
        ):
            current_section = line.strip()
            sections.setdefault(current_section, [])
            idx += 2
            continue
        sections.setdefault(current_section, []).append(line)
        idx += 1

    summary = " ".join(s.strip() for s in sections.get("Summary", []) if s.strip())
    return_lines = sections.get("Returns", []) or sections.get("Yields", [])
    return {
        "summary": summary,
        "parameters": _parse_section_items(sections.get("Parameters", [])),
        "returns": _parse_section_items(return_lines),
        "raises": _parse_section_items(sections.get("Raises", [])),
        "examples": [s for s in sections.get("Examples", []) if s.strip()],
    }


def _format_default(value: Any) -> Any:
    """Convert inspect.Parameter default values into JSON-serializable representations."""
    if value is inspect.Parameter.empty:
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def _introspect_callable(name: str, func: Any) -> dict[str, Any]:
    """Introspect a method or constructor into a typed JSON tool definition."""
    sig = inspect.signature(func)
    parsed_doc = parse_numpy_docstring(inspect.getdoc(func))
    doc_param_map = {p["name"]: p["description"] for p in parsed_doc["parameters"]}

    params: list[dict[str, Any]] = []
    for param_name, param in sig.parameters.items():
        if param_name in {"self", "cls"}:
            continue
        ann = str(param.annotation) if param.annotation is not inspect.Parameter.empty else "Any"
        required = param.default is inspect.Parameter.empty and param.kind not in {
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        }
        entry: dict[str, Any] = {
            "name": param_name,
            "annotation": ann,
            "kind": param.kind.name.lower(),
            "required": required,
            "default": _format_default(param.default),
            "description": doc_param_map.get(param_name, ""),
        }
        params.append(entry)

    ret_ann = (
        str(sig.return_annotation)
        if sig.return_annotation is not inspect.Signature.empty
        else "Any"
    )
    return {
        "name": name,
        "summary": parsed_doc["summary"],
        "parameters": params,
        "return_type": ret_ann,
        "returns": parsed_doc["returns"],
        "raises": parsed_doc["raises"],
        "examples": parsed_doc["examples"],
    }


def generate_class_schema(target_cls: type[Any]) -> dict[str, Any]:
    """Generate a JSON-serializable tool/API schema for an OpenStudio public class.

    Parameters
    ----------
    target_cls : type[Any]
        Public SDK class to introspect (for example ``Canvas`` or ``Document``).

    Returns
    -------
    dict[str, Any]
        Structured JSON schema mapping constructor, properties, and public method signatures.
    """
    class_doc = parse_numpy_docstring(inspect.getdoc(target_cls))
    init_schema = _introspect_callable("__init__", target_cls.__init__)

    properties: list[dict[str, str]] = []
    methods: list[dict[str, Any]] = []

    for attr_name in sorted(target_cls.__dict__.keys()):
        if attr_name.startswith("_"):
            continue
        attr = getattr(target_cls, attr_name)
        raw_attr = target_cls.__dict__[attr_name]
        if isinstance(raw_attr, property):
            prop_doc = parse_numpy_docstring(inspect.getdoc(raw_attr.fget))
            ret = "Any"
            if raw_attr.fget is not None:
                sig = inspect.signature(raw_attr.fget)
                if sig.return_annotation is not inspect.Signature.empty:
                    ret = str(sig.return_annotation)
            properties.append({"name": attr_name, "type": ret, "summary": prop_doc["summary"]})
        elif callable(attr):
            methods.append(_introspect_callable(attr_name, attr))

    return {
        "class_name": target_cls.__name__,
        "module": target_cls.__module__,
        "summary": class_doc["summary"],
        "constructor": init_schema,
        "properties": properties,
        "methods": methods,
        "examples": class_doc["examples"],
    }


def build_api_schemas() -> dict[str, dict[str, Any]]:
    """Build complete structured API schema payloads for ``canvas`` and ``document``.

    Returns
    -------
    dict[str, dict[str, Any]]
        Dictionary with keys ``"canvas"`` and ``"document"`` mapping to JSON-ready dicts.
    """
    canvas_schema: dict[str, Any] = {
        "schema_version": "1.0.0",
        "domain": "canvas",
        "primary_class": generate_class_schema(Canvas),
        "supporting_types": [
            generate_class_schema(cls)
            for cls in (
                Session,
                BrandTheme,
                Rect,
                Anchor,
                Padding,
                FontStyle,
                BlendMode,
                DropShadow,
                ColorAdjustment,
                LayerFilter,
                LinearGradient,
                RadialGradient,
                FlexContainer,
                GroupLayer,
                ShapeLayer,
                TextLayer,
                RichTextLayer,
                TextSpan,
                PathLayer,
                ArrowHead,
                ImageLayer,
            )
        ],
    }
    document_schema: dict[str, Any] = {
        "schema_version": "1.0.0",
        "domain": "document",
        "primary_class": generate_class_schema(Document),
        "supporting_types": [
            generate_class_schema(cls)
            for cls in (
                Session,
                Page,
                PageSize,
                Padding,
                Rect,
                Heading,
                Paragraph,
                BulletList,
                Grid,
                Table,
                Chart,
                Callout,
                CanvasEmbed,
                Spacer,
                Divider,
                PageBreak,
                TableOfContents,
                MetricStrip,
                Footnote,
            )
        ],
    }
    timeline_schema: dict[str, Any] = {
        "schema_version": "1.0.0",
        "domain": "timeline",
        "primary_class": generate_class_schema(Timeline),
        "supporting_types": [
            generate_class_schema(cls)
            for cls in (
                Session,
                Track,
                Clip,
                Keyframe,
                Easing,
                Transition,
                Camera2D,
                Caption,
                AudioCue,
                AudioTrack,
                AudioClip,
                AnimatedCounterClip,
                AnimatedChartClip,
            )
        ],
    }
    return {"canvas": canvas_schema, "document": document_schema, "timeline": timeline_schema}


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
    target_dir = (
        Path(output_dir) if output_dir is not None else Path(__file__).resolve().parent / "schemas"
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    schemas = build_api_schemas()
    written: dict[str, Path] = {}
    for key, payload in schemas.items():
        out_path = target_dir / f"{key}_api.json"
        out_path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        written[key] = out_path.resolve()
    return written


def verify_api_schemas(output_dir: str | Path | None = None) -> bool:
    """Verify on-disk schema files match live SDK introspection and have complete summaries.

    Parameters
    ----------
    output_dir : str or Path or None, default=None
        Directory containing ``canvas_api.json`` and ``document_api.json``.

    Returns
    -------
    bool
        ``True`` if on-disk schemas are up to date and every public method has a summary.
    """
    target_dir = (
        Path(output_dir) if output_dir is not None else Path(__file__).resolve().parent / "schemas"
    )
    expected = build_api_schemas()
    for key, payload in expected.items():
        primary = payload["primary_class"]
        for method in primary["methods"]:
            if not method["summary"]:
                raise ValueError(
                    f"Public method {primary['class_name']}.{method['name']} is missing a summary."
                )
        disk_path = target_dir / f"{key}_api.json"
        if not disk_path.exists():
            return False
        on_disk = json.loads(disk_path.read_text(encoding="utf-8"))
        if on_disk != payload:
            return False
    return True


def _main() -> int:
    parser = argparse.ArgumentParser(description="Generate or verify OpenStudio JSON API schemas.")
    parser.add_argument(
        "--verify",
        "--check",
        dest="verify",
        action="store_true",
        help="Verify that on-disk schemas match live SDK docstrings without modifying files.",
    )
    args = parser.parse_args()
    if args.verify:
        if not verify_api_schemas():
            print("Schema verification failed: run generate_schemas.py to regenerate.")
            return 1
        print(
            "Schema verification passed: canvas_api.json, document_api.json, "
            "and timeline_api.json are in sync."
        )
        return 0
    written = export_api_schemas()
    for key, path in written.items():
        print(f"Wrote {key} schema -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

__all__ = [
    "build_api_schemas",
    "export_api_schemas",
    "generate_class_schema",
    "parse_numpy_docstring",
    "verify_api_schemas",
]
