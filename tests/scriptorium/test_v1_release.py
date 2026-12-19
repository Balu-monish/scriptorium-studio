"""V1: version numbers agree and the release pack holds the build and docs, never personal files."""
from __future__ import annotations

import hashlib
import importlib.util
import re
import zipfile

from pathlib import Path

import pytest

from scriptorium import __version__

ROOT = Path(__file__).resolve().parents[2]


def _release():
    spec = importlib.util.spec_from_file_location("studio_release", ROOT / "setup" / "studio" / "release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_version_numbers_agree():
    text = (ROOT / "setup" / "studio" / "version.txt").read_text(encoding="utf-8")
    parts = tuple(int(n) for n in __version__.split("."))
    assert len(parts) == 3
    assert f'"FileVersion", "{__version__}"' in text and f'"ProductVersion", "{__version__}"' in text
    assert f"filevers=({parts[0]}, {parts[1]}, {parts[2]}, 0)" in text
    assert _release().version() == __version__
    notes = (ROOT / "setup" / "studio" / "RELEASE-NOTES.md").read_text(encoding="utf-8")
    assert notes.startswith(f"# Scriptorium Studio {__version__}\n")
    assert f"ScriptoriumStudio-{__version__}-win64.zip" in notes


def test_pack_holds_build_and_docs_but_no_personal_files(tmp_path):
    release = _release()
    dist = tmp_path / "dist"
    (dist / "_internal" / "PyQt6").mkdir(parents=True)
    (dist / "ScriptoriumStudio.exe").write_bytes(b"MZ")
    (dist / "_internal" / "PyQt6" / "Qt6Core.dll").write_bytes(b"dll")
    (dist / "studio-settings.yaml").write_text("projects-root: D:/Private\n")
    (dist / "studio-recovery" / "book").mkdir(parents=True)
    (dist / "studio-recovery" / "book" / "draft.txt").write_text("private draft")
    (dist / "_internal" / "crash.log").write_text("log")
    (dist / "_internal" / "__pycache__").mkdir()
    (dist / "_internal" / "__pycache__" / "x.pyc").write_bytes(b"pyc")

    pack = release.makePack(dist, tmp_path / "out", "1.2.3")

    assert pack.name == "ScriptoriumStudio-1.2.3-win64.zip"
    names = set(zipfile.ZipFile(pack).namelist())
    top = "ScriptoriumStudio-1.2.3/"
    assert names == {top + n for n in ("ScriptoriumStudio.exe", "_internal/PyQt6/Qt6Core.dll", "README.md",
                                       "LICENSE.md", "RELEASE-NOTES.md", "firewall.ps1")}
    sums = (tmp_path / "out" / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert sums == f"{hashlib.sha256(pack.read_bytes()).hexdigest()}  {pack.name}\n"


def test_pack_refuses_without_a_build(tmp_path):
    with pytest.raises(SystemExit, match="build the exe first"):
        _release().makePack(tmp_path, tmp_path / "out", "1.0.0")


def test_personal_pattern_keeps_similar_names():
    personal = _release().PERSONAL
    assert personal.search("studio-settings.yaml") and personal.search("studio-recovery/a/b.txt")
    assert not personal.search("_internal/scriptorium/assets/themes/scriptorium_light.toml")
    assert not personal.search("_internal/catalog.yaml") and not re.search(personal, "logo.png")
