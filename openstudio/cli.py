"""Unified command-line interface for running OpenStudio scripts, schemas, MCP, and viewport."""

from __future__ import annotations

import argparse
import importlib
import json
import runpy
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from openstudio import Canvas, Document, FontRegistry, FontStyle
from openstudio.core.probe import probe_host_environment


def _cmd_run(script: str) -> int:
    """Execute a Python script file using the current OpenStudio environment."""
    script_path = Path(script)
    if not script_path.exists():
        print(f"Error: script not found: {script_path}", file=sys.stderr)
        return 1
    runpy.run_path(str(script_path), run_name="__main__")
    return 0


def _cmd_schemas(*, verify: bool) -> int:
    """Generate or verify JSON API schemas via ``agent_kit.generate_schemas``."""
    mod = importlib.import_module("agent_kit.generate_schemas")
    if verify:
        ok = bool(mod.verify_api_schemas())
        if not ok:
            print("Schema verification failed: regenerate with `openstudio schemas`.")
            return 1
        print("Schema verification passed.")
        return 0
    written: dict[str, Path] = mod.export_api_schemas()
    for key, path in written.items():
        print(f"Wrote {key} schema -> {path}")
    return 0


def _cmd_mcp() -> int:
    """Launch the stdio OpenStudio MCP server."""
    from openstudio.mcp_server import run_stdio_server

    run_stdio_server()
    return 0


def _cmd_viewport(*, host: str, port: int) -> int:
    """Launch the optional decoupled PySide6 live desktop viewport."""
    mod = importlib.import_module("desktop_app.main")
    return int(mod.launch_viewport(host=host, port=port))


def _cmd_doctor() -> int:
    """Run headless environment diagnostics and print a JSON health report."""
    ttf_sans = FontRegistry.resolve_ttf_path("sans", FontStyle.REGULAR)
    ttf_serif = FontRegistry.resolve_ttf_path("serif", FontStyle.REGULAR)
    ttf_mono = FontRegistry.resolve_ttf_path("mono", FontStyle.REGULAR)
    ttf_symbol = FontRegistry.resolve_symbol_fallback_path()
    canvas = Canvas(128, 64, background="#0F172A", id="doctor_canvas")
    with canvas.transaction("smoke"):
        canvas.add_text("OK", font_size=18, color="#FFFFFF")
    arr = canvas.render_array()

    doc = Document(size="A4", title="Doctor Smoke")
    with doc.transaction("smoke"):
        doc.add_heading("OpenStudio Doctor", level=1)
    pdf_ok = doc.render_pdf_bytes().startswith(b"%PDF-")

    proc = subprocess.run(
        [sys.executable, "-c", "import sys, openstudio; assert 'PySide6' not in sys.modules"],
        check=False,
        capture_output=True,
    )
    headless_isolated = proc.returncode == 0
    host_env = probe_host_environment()
    from openstudio.core.perf import benchmark_turn1_render

    turn1_perf = benchmark_turn1_render()
    report = {
        "python": sys.version.split()[0],
        "headless_isolated": headless_isolated,
        "ttf_sans": str(ttf_sans),
        "ttf_serif": str(ttf_serif),
        "ttf_mono": str(ttf_mono),
        "ttf_symbol_fallback": str(ttf_symbol) if ttf_symbol is not None else None,
        "canvas_smoke_shape": list(arr.shape),
        "document_pdf_ok": pdf_ok,
        "turn1_perf": turn1_perf,
        "host_environment": host_env.to_dict(),
        "status": (
            "OK"
            if (
                headless_isolated
                and pdf_ok
                and host_env.within_2gb_budget
                and bool(turn1_perf["within_1500ms_budget"])
            )
            else "WARN"
        ),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "OK" else 1


def build_mcp_client_config(client: str = "generic") -> dict[str, object]:
    """Generate a ready-to-use MCP client JSON configuration for ``openstudio``.

    Parameters
    ----------
    client : str, default="generic"
        Target MCP client (``"claude"``, ``"gemini"``, ``"cursor"``, or ``"generic"``).

    Returns
    -------
    dict[str, object]
        JSON-serializable MCP configuration payload pointing to the active Python interpreter.
    """
    entry = {
        "command": sys.executable,
        "args": ["-m", "openstudio.cli", "mcp"],
    }
    key = client.strip().lower()
    if key not in {"claude", "gemini", "cursor", "generic"}:
        raise ValueError(
            f"Unsupported MCP client {client!r}. "
            "Expected 'claude', 'gemini', 'cursor', or 'generic'."
        )
    return {"mcpServers": {"openstudio": entry}}


def _cmd_init_mcp(*, client: str, write: bool, output: str | None) -> int:
    """Print or write a ready-to-use MCP client JSON config for OpenStudio."""
    payload = build_mcp_client_config(client=client)
    rendered = json.dumps(payload, indent=2) + "\n"
    if write:
        target = Path(output) if output is not None else Path(f"openstudio_mcp_{client}.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8")
        print(f"Wrote {client} MCP config -> {target.resolve()}")
    else:
        print(rendered, end="")
    return 0


def _cmd_watch(script: str, *, interval: float = 0.5, once: bool = False) -> int:
    """Watch an OpenStudio Python script and re-render automatically on save (Ctrl+S)."""
    import time

    script_path = Path(script)
    if not script_path.exists():
        print(f"Error: script not found: {script_path}", file=sys.stderr)
        return 1

    last_mtime = -1
    while True:
        try:
            mtime = script_path.stat().st_mtime_ns
        except OSError:
            mtime = last_mtime
        if mtime != last_mtime:
            last_mtime = mtime
            t0 = time.perf_counter()
            try:
                runpy.run_path(str(script_path), run_name="__main__")
                ms = (time.perf_counter() - t0) * 1000.0
                print(f"[watch] Rendered {script_path.name} in {ms:.1f} ms")
            except Exception as exc:  # noqa: BLE001
                print(f"[watch] Error in {script_path.name}: {exc}", file=sys.stderr)
                if once:
                    return 1
            if once:
                return 0
        try:
            time.sleep(max(0.05, float(interval)))
        except KeyboardInterrupt:
            return 0


def _cmd_packs(
    *,
    action: str,
    name: str | None = None,
    offline: bool = False,
    packs_dir: str | None = None,
) -> int:
    """List or install pinned public open-source asset packs."""
    from openstudio.packs import PackManager

    mgr = PackManager(packs_dir=Path(packs_dir) if packs_dir is not None else None)
    if action == "list":
        payload = [st.to_dict() for st in mgr.list_packs()]
        print(json.dumps(payload, indent=2))
        return 0
    if action == "install":
        if not name:
            print("Error: pack name is required for `openstudio packs install`.", file=sys.stderr)
            return 1
        status = mgr.install_pack(name, offline=offline)
        print(json.dumps(status.to_dict(), indent=2))
        return 0
    return 1


def build_parser() -> argparse.ArgumentParser:
    """Build the ``openstudio`` CLI argument parser.

    Returns
    -------
    argparse.ArgumentParser
        Configured CLI parser supporting ``run``, ``schemas``, ``mcp``, ``viewport``,
        and ``doctor`` subcommands.
    """
    parser = argparse.ArgumentParser(
        prog="openstudio",
        description="OpenStudio AI-Native Headless Creative & Productivity CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Execute an OpenStudio Python script.")
    run_p.add_argument("script", help="Path to the Python script to execute.")

    watch_p = sub.add_parser("watch", help="Live hot-reload dev loop re-rendering on save.")
    watch_p.add_argument("script", help="Path to the Python script to watch.")
    watch_p.add_argument("--interval", type=float, default=0.5, help="Poll interval in seconds.")
    watch_p.add_argument(
        "--once", action="store_true", help="Run one render cycle and exit (for CI/testing)."
    )

    schema_p = sub.add_parser("schemas", help="Generate or verify JSON API schemas.")
    schema_p.add_argument(
        "--verify",
        "--check",
        dest="verify",
        action="store_true",
        help="Verify on-disk schemas match live SDK docstrings.",
    )

    sub.add_parser("mcp", help="Start the stdio Model Context Protocol (MCP) server.")

    vp_p = sub.add_parser("viewport", help="Launch the optional PySide6 live viewport.")
    vp_p.add_argument("--host", default="127.0.0.1", help="WebSocket bind host.")
    vp_p.add_argument("--port", type=int, default=8765, help="WebSocket bind port.")

    sub.add_parser("doctor", help="Verify headless isolation, bundled fonts, and engines.")

    init_p = sub.add_parser("init-mcp", help="Generate ready-to-use MCP client JSON config.")
    init_p.add_argument(
        "--client",
        choices=["claude", "gemini", "cursor", "generic"],
        default="generic",
        help="Target MCP host client.",
    )
    init_p.add_argument(
        "--write",
        action="store_true",
        help="Write the generated JSON config to disk instead of stdout.",
    )
    init_p.add_argument(
        "--output",
        default=None,
        help="Optional output file path when --write is specified.",
    )

    packs_p = sub.add_parser("packs", help="List or install pinned public asset packs.")
    packs_sub = packs_p.add_subparsers(dest="packs_action", required=True)
    packs_list_p = packs_sub.add_parser("list", help="List available public asset packs.")
    packs_list_p.add_argument("--packs-dir", default=None, help="Optional cache directory.")
    packs_inst_p = packs_sub.add_parser("install", help="Install a pinned public asset pack.")
    packs_inst_p.add_argument("name", help="Pack name from packs_manifest.json.")
    packs_inst_p.add_argument(
        "--offline",
        action="store_true",
        help="Use deterministic built-in offline cache without network access.",
    )
    packs_inst_p.add_argument("--packs-dir", default=None, help="Optional cache directory.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the OpenStudio CLI entry point.

    Parameters
    ----------
    argv : Sequence[str] or None, default=None
        Optional CLI arguments; defaults to ``sys.argv[1:]``.

    Returns
    -------
    int
        Process exit code (``0`` on success).
    """
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "run":
        return _cmd_run(args.script)
    if args.command == "watch":
        return _cmd_watch(
            args.script,
            interval=float(args.interval),
            once=bool(args.once),
        )
    if args.command == "schemas":
        return _cmd_schemas(verify=bool(args.verify))
    if args.command == "mcp":
        return _cmd_mcp()
    if args.command == "viewport":
        return _cmd_viewport(host=str(args.host), port=int(args.port))
    if args.command == "doctor":
        return _cmd_doctor()
    if args.command == "init-mcp":
        return _cmd_init_mcp(
            client=str(args.client),
            write=bool(args.write),
            output=str(args.output) if args.output is not None else None,
        )
    if args.command == "packs":
        return _cmd_packs(
            action=str(args.packs_action),
            name=str(args.name) if getattr(args, "name", None) is not None else None,
            offline=bool(getattr(args, "offline", False)),
            packs_dir=(
                str(args.packs_dir) if getattr(args, "packs_dir", None) is not None else None
            ),
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

__all__ = ["build_parser", "main"]
