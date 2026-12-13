"""Tests for Phase 6 Pinned Public Asset Pack Manager, SHA-256 verification, and icons."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openstudio import Canvas, HtmlBlock, PackIntegrityError, PackManager, icon
from openstudio.cli import main as cli_main


def test_pack_manager_list_and_offline_install_fallback(tmp_path: Path) -> None:
    """Verify PackManager lists manifest packs and installs offline without network access."""
    mgr = PackManager(packs_dir=tmp_path / "packs")
    packs = mgr.list_packs()
    names = {p.name for p in packs}
    assert {"lucide-core", "tabler-ui", "google-fonts-display", "public-domain-stickers"} <= names
    assert all(not p.installed for p in packs)

    # Offline install materializes SVG icons cleanly under packs_dir.
    status = mgr.install_pack("lucide-core", offline=True)
    assert status.installed is True
    assert status.source == "offline_cache"
    assert (tmp_path / "packs" / "lucide-core" / "zap.svg").is_file()

    # Network failure on an unreachable pack URL falls back cleanly to offline cache.
    fallback_status = mgr.install_pack("public-domain-stickers", offline=False, timeout=0.5)
    assert fallback_status.installed is True
    assert fallback_status.source == "offline_cache"

    assert mgr.uninstall_pack("lucide-core") is True
    assert mgr.is_installed("lucide-core") is False


def test_pack_manager_sha256_verification_failure_raises_os_e603(tmp_path: Path) -> None:
    """Verify tampered payload bytes raise PackIntegrityError (OS-E603)."""
    mgr = PackManager(packs_dir=tmp_path / "packs")
    with pytest.raises(PackIntegrityError) as exc_info:
        mgr.install_pack("lucide-core", source_bytes=b"tampered-corrupt-bytes")
    assert exc_info.value.code == "OS-E603"
    assert exc_info.value.details["pack_name"] == "lucide-core"

    # Matching empty-bytes SHA-256 passes verification cleanly.
    ok_status = mgr.install_pack("lucide-core", source_bytes=b"")
    assert ok_status.installed is True
    assert ok_status.source == "verified_download"


def test_icon_python_api_and_html_block_os_icon_expansion(tmp_path: Path) -> None:
    """Verify ``icon()`` and ``<os-icon name='zap' />`` expand harmonized SVGs in HtmlBlock."""
    svg = icon("zap", style="MidnightPro", size=28)
    assert svg.startswith("<svg")
    assert 'width="28"' in svg
    assert "<polygon" in svg

    markup = (
        '<div class="flex items-center gap-3 p-4 rounded-xl bg-surface">'
        '<os-icon name="zap" size="24" />'
        '<span class="text-primary font-heading">Fast Engine</span>'
        "</div>"
    )
    block = HtmlBlock(markup=markup, width=320, height=96, style="MidnightPro", use_cache=False)
    doc = block.build_document()
    assert "<os-icon" not in doc
    assert "<svg" in doc

    canvas = Canvas(400, 160, background="#0B1120", id="icon_canvas")
    with canvas.transaction("mount_icon_card"):
        canvas.add_html_block(markup, x=40, y=32, width=320, height=96, style="MidnightPro")
    img = canvas.render_image()
    assert img.size == (400, 160)


def test_cli_packs_list_and_install(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Verify ``openstudio packs list`` and ``openstudio packs install --offline`` CLI commands."""
    packs_dir = tmp_path / "cli_packs"
    assert cli_main(["packs", "list", "--packs-dir", str(packs_dir)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert any(item["name"] == "lucide-core" for item in listed)

    assert (
        cli_main(["packs", "install", "lucide-core", "--offline", "--packs-dir", str(packs_dir)])
        == 0
    )
    installed = json.loads(capsys.readouterr().out)
    assert installed["installed"] is True
    assert installed["source"] == "offline_cache"
