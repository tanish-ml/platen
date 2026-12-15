"""Unified command-line interface for running OpenStudio scripts, schemas, MCP, and viewport."""

from __future__ import annotations

import argparse
import importlib
import json
import platform
import runpy
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from platen import Canvas, Document, FontRegistry, FontStyle
from platen.core.probe import probe_host_environment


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
    from platen.mcp_server import run_stdio_server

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
        doc.add_heading("Platen Doctor", level=1)
    pdf_ok = doc.render_pdf_bytes().startswith(b"%PDF-")

    proc = subprocess.run(
        [sys.executable, "-c", "import sys, platen; assert 'PySide6' not in sys.modules"],
        check=False,
        capture_output=True,
    )
    headless_isolated = proc.returncode == 0
    host_env = probe_host_environment()
    from platen.canvas.backend import resolve_backend, takumi_available
    from platen.canvas.browser_pool import is_browser_disabled
    from platen.core.perf import GLOBAL_TELEMETRY, benchmark_turn1_render

    turn1_perf = benchmark_turn1_render()
    report = {
        "python": sys.version.split()[0],
        "headless_isolated": headless_isolated,
        "takumi_ready": takumi_available(),
        "active_backend": resolve_backend("auto").name,
        "browser_disabled": is_browser_disabled(),
        "ttf_sans": str(ttf_sans),
        "ttf_serif": str(ttf_serif),
        "ttf_mono": str(ttf_mono),
        "ttf_symbol_fallback": str(ttf_symbol) if ttf_symbol is not None else None,
        "canvas_smoke_shape": list(arr.shape),
        "document_pdf_ok": pdf_ok,
        "turn1_perf": turn1_perf,
        "telemetry": GLOBAL_TELEMETRY.snapshot(),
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


def build_mcp_client_config(
    client: str = "generic",
    *,
    use_uvx: bool = False,
) -> dict[str, object]:
    """Generate a ready-to-use MCP client JSON configuration for ``openstudio``.

    Parameters
    ----------
    client : str, default="generic"
        Target MCP client (``"claude"``, ``"gemini"``, ``"cursor"``, or ``"generic"``).
    use_uvx : bool, default=False
        When ``True``, emit a zero-install ``uvx platen-mcp`` command entry.

    Returns
    -------
    dict[str, object]
        JSON-serializable MCP configuration payload pointing to the active Python interpreter
        or ``uvx`` launcher.
    """
    entry: dict[str, object]
    if use_uvx:
        entry = {
            "command": "uvx",
            "args": ["platen-mcp"],
        }
    else:
        entry = {
            "command": sys.executable,
            "args": ["-m", "platen.cli", "mcp"],
        }
    key = client.strip().lower()
    if key not in {"claude", "gemini", "cursor", "generic"}:
        raise ValueError(
            f"Unsupported MCP client {client!r}. "
            "Expected 'claude', 'gemini', 'cursor', or 'generic'."
        )
    return {"mcpServers": {"platen": entry}}


def run_setup(*, check: bool = False, install_browser: bool = False) -> dict[str, object]:
    """Inspect and optionally bootstrap the OpenStudio v3.0 headless runtime.

    Parameters
    ----------
    check : bool, default=False
        When ``True``, perform a read-only readiness check without modifying the host.
    install_browser : bool, default=False
        When ``True`` (and ``check`` is ``False``), install Playwright's Chromium browser.

    Returns
    -------
    dict[str, object]
        Structured JSON-serializable setup report covering OS, browser, Typst/MiTeX, and fonts.
    """
    host_env = probe_host_environment()
    host_dict = host_env.to_dict()
    raw_tools = host_dict.get("tools", {})
    tools = raw_tools if isinstance(raw_tools, dict) else {}
    browser_info = tools.get("browser", {}) if isinstance(tools.get("browser"), dict) else {}
    browser_ready = bool(browser_info.get("available", False))
    host_browser = browser_info.get("path")

    typst_ready = False
    try:
        importlib.import_module("typst")
        typst_ready = True
    except Exception:  # noqa: BLE001
        typst_ready = False

    mitex_manifest = (
        Path(__file__).resolve().parent
        / "assets"
        / "typst_packages"
        / "preview"
        / "mitex"
        / "0.2.8"
        / "typst.toml"
    )
    mitex_vendored = mitex_manifest.is_file()

    fonts_ready = (
        FontRegistry.resolve_ttf_path("sans", FontStyle.REGULAR).is_file()
        and FontRegistry.resolve_ttf_path("serif", FontStyle.REGULAR).is_file()
        and FontRegistry.resolve_ttf_path("mono", FontStyle.REGULAR).is_file()
    )

    browser_installed = False
    install_error: str | None = None
    if install_browser and not check:
        proc = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            browser_installed = True
            browser_ready = True
        else:
            install_error = (proc.stderr or proc.stdout or "playwright install failed").strip()

    os_name = {"Darwin": "macOS"}.get(platform.system(), platform.system())
    status = "OK" if (typst_ready and mitex_vendored and fonts_ready and browser_ready) else "WARN"
    if typst_ready and mitex_vendored and fonts_ready and not browser_ready:
        status = "NEEDS_BROWSER"

    return {
        "os": os_name,
        "python": sys.version.split()[0],
        "package_name": "platen",
        "import_name": "platen",
        "check_only": check,
        "browser_ready": browser_ready,
        "host_browser": host_browser,
        "browser_installed": browser_installed,
        "install_error": install_error,
        "typst_ready": typst_ready,
        "mitex_vendored": mitex_vendored,
        "bundled_fonts_ready": fonts_ready,
        "core_package_mb": round(float(host_env.core_package_mb), 2),
        "uvx_mcp_command": "uvx platen-mcp",
        "status": status,
    }


def _cmd_setup(*, check: bool, install_browser: bool) -> int:
    """Run ``openstudio setup`` and print a structured JSON environment report."""
    report = run_setup(check=check, install_browser=install_browser)
    print(json.dumps(report, indent=2))
    if report["install_error"]:
        return 1
    if (
        bool(report["typst_ready"])
        and bool(report["mitex_vendored"])
        and bool(report["bundled_fonts_ready"])
    ):
        return 0
    return 1


def _cmd_init_mcp(*, client: str, write: bool, output: str | None, use_uvx: bool = False) -> int:
    """Print or write a ready-to-use MCP client JSON config for OpenStudio."""
    payload = build_mcp_client_config(client=client, use_uvx=use_uvx)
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
    from platen.packs import PackManager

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
        prog="platen",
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

    setup_p = sub.add_parser(
        "setup",
        help="Check or bootstrap Chromium, Typst/MiTeX, and bundled fonts.",
    )
    setup_p.add_argument(
        "--check",
        action="store_true",
        help="Read-only environment readiness check (safe for CI).",
    )
    setup_p.add_argument(
        "--install-browser",
        action="store_true",
        help="Install Playwright's Chromium binary if no host browser is detected.",
    )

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
    init_p.add_argument(
        "--uvx",
        action="store_true",
        help="Emit zero-install `uvx platen-mcp` entry.",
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
    if args.command == "setup":
        return _cmd_setup(
            check=bool(args.check),
            install_browser=bool(args.install_browser),
        )
    if args.command == "init-mcp":
        return _cmd_init_mcp(
            client=str(args.client),
            write=bool(args.write),
            output=str(args.output) if args.output is not None else None,
            use_uvx=bool(getattr(args, "uvx", False)),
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

__all__ = ["build_mcp_client_config", "build_parser", "main", "run_setup"]
