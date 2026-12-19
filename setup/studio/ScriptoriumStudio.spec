# PyInstaller spec for Scriptorium Studio (W9.1). Build from the app folder:
#   .venv\Scripts\python -m PyInstaller --noconfirm --clean setup\studio\ScriptoriumStudio.spec
# Output: dist\ScriptoriumStudio\ScriptoriumStudio.exe (one folder; start the exe).
# ruff: noqa
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
NAME = "ScriptoriumStudio"

datas = [
    (str(ROOT / "novelwriter" / "assets"), "assets"),  # novelWriter looks next to its package when frozen
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "scriptorium" / "assets"), "scriptorium/assets"),  # Studio icons and themes (design.ASSETS)
    (str(ROOT / "LICENSE.md"), "."),
]
azgaar = ROOT / "vendor" / "azgaar"
if (azgaar / "index.html").is_file():
    datas.append((str(azgaar), "vendor/azgaar"))
else:
    print("WARNING: vendor/azgaar is missing: Maps will say Azgaar is not installed (see BUILD.md)")
datas += collect_data_files("enchant")

a = Analysis(
    [str(ROOT / "novelWriter.py")],
    pathex=[str(ROOT)],
    binaries=collect_dynamic_libs("enchant"),
    datas=datas,
    hiddenimports=collect_submodules("scriptorium") + collect_submodules("novelwriter") + ["scriptorium_harper"],
    excludes=["pytest", "pytestqt", "_pytest", "tkinter", "unittest.mock"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    icon=str(ROOT / "setup" / "windows" / "novelWriter.ico"),
    console=False,
    version=str(Path(SPECPATH) / "version.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME)
