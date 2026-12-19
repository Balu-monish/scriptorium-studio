"""Make the Scriptorium Studio release pack from a finished PyInstaller build.

Usage, from the studio folder after building the exe (see BUILD.md):

    .venv\\Scripts\\python setup\\studio\\release.py [--dist dist\\ScriptoriumStudio] [--out release]

Writes ``ScriptoriumStudio-<version>-win64.zip`` and ``SHA256SUMS.txt`` into the output folder.
The zip holds one folder, ``ScriptoriumStudio-<version>``, with the exe and its ``_internal``
folder, the README, licence, release notes and the firewall script. Personal files that appear
next to the exe once it has been run (settings, recovery drafts, logs) are never packed.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile

from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXE = "ScriptoriumStudio.exe"
DOCS = {
    "README.md": ROOT / "README.md",
    "LICENSE.md": ROOT / "LICENSE.md",
    "RELEASE-NOTES.md": ROOT / "setup" / "studio" / "RELEASE-NOTES.md",
    "firewall.ps1": ROOT / "setup" / "studio" / "firewall.ps1",
}
# Created next to the exe by a real session: they belong to the writer, not to the release.
PERSONAL = re.compile(r"(^|/)(studio-settings\.yaml|studio-recovery|.*\.log|__pycache__)(/|$)", re.IGNORECASE)


def version() -> str:
    """The version from scriptorium/__init__.py, read without importing Qt."""
    text = (ROOT / "scriptorium" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise SystemExit("No __version__ in scriptorium/__init__.py")
    return match.group(1)


def packFiles(dist: Path, top: str) -> Iterator[tuple[Path, str]]:
    """Yield (file on disk, name in the zip) for the build folder and the docs."""
    for path in sorted(dist.rglob("*")):
        rel = path.relative_to(dist).as_posix()
        if path.is_file() and not PERSONAL.search(rel):
            yield path, f"{top}/{rel}"
    for name, path in DOCS.items():
        yield path, f"{top}/{name}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def makePack(dist: Path, out: Path, ver: str) -> Path:
    """Write the zip and SHA256SUMS.txt; return the zip path."""
    if not (dist / EXE).is_file():
        raise SystemExit(f"No {EXE} in {dist}: build the exe first (BUILD.md)")
    missing = [str(path) for path in DOCS.values() if not path.is_file()]
    if missing:
        raise SystemExit(f"Missing release files: {', '.join(missing)}")
    top = f"ScriptoriumStudio-{ver}"
    out.mkdir(parents=True, exist_ok=True)
    pack = out / f"{top}-win64.zip"
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, name in packFiles(dist, top):
            archive.write(path, name)
    (out / "SHA256SUMS.txt").write_text(f"{sha256(pack)}  {pack.name}\n", encoding="utf-8", newline="\n")
    return pack


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, default=ROOT / "dist" / "ScriptoriumStudio")
    parser.add_argument("--out", type=Path, default=ROOT / "release")
    args = parser.parse_args(argv)
    pack = makePack(args.dist, args.out, version())
    print(f"{pack} ({pack.stat().st_size / 1e6:.0f} MB)")
    print((args.out / "SHA256SUMS.txt").read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
