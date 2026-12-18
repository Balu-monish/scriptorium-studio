"""Scriptorium W8: maps (Azgaar offline in a web view), World\\ files, place "Open map" (QW8.1-QW8.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from novelwriter.guimain import GuiMain

from scriptorium import maps
from scriptorium.project import Settings
from tests.scriptorium.test_w2 import _write
from tests.scriptorium.test_w4 import _project

pytestmark = pytest.mark.gui

GENERATE_MS = 90000
CTRL_S = "document.dispatchEvent(new KeyboardEvent('keydown', {code: 'KeyS', ctrlKey: true, bubbles: true})); 1"
needsAzgaar = pytest.mark.skipif(
    not (maps.APP_DIR / "index.html").is_file(), reason="Azgaar build not installed in vendor/azgaar (BUILD.md)"
)


def testW8_ResolveRequestStaysInside(tmp_path: Path, studioSettings: Path):
    app = tmp_path / "azgaar"
    _write(app / "index.html", "<html></html>")
    _write(app / "js/main.js", "x")
    world = tmp_path / "World"
    _write(world / "Ember.map", "map")
    _write(tmp_path / "secret.txt", "no")
    s = Settings(studioSettings)
    s.data["azgaar-path"] = str(app)
    s.save()
    assert maps.resolveRequest("/", world) == app / "index.html"
    assert maps.resolveRequest("/js/main.js", world) == app / "js/main.js"
    assert maps.resolveRequest("/world/Ember.map", world) == world / "Ember.map"
    assert maps.resolveRequest("/world/../secret.txt", world) is None
    assert maps.resolveRequest("/../secret.txt", world) is None
    assert maps.resolveRequest("/world/Ember.map", None) is None
    assert maps.resolveRequest("/missing.js", world) is None


def testW8_PreparedBeforeTheApp():
    """hooks.py registers the scheme at import, before novelWriter (or pytest-qt) makes the app."""
    assert maps.PREPARED


# In the real window


@pytest.fixture
def studio(tmp_path: Path, studioSettings: Path) -> Path:
    root = tmp_path / "Projects"
    proj = _project(root)
    Settings(studioSettings).projectsRoot = root
    return proj


def _js(qtbot, win: maps.MapsWindow, code: str, timeout: int = 10000):
    box: list = []
    win.page.runJavaScript(code, lambda r: box.append(r))
    qtbot.waitUntil(lambda: bool(box), timeout=timeout)
    return box[0]


def _maps(qtbot, nwGUI: GuiMain, studio: Path) -> maps.MapsWindow:
    nwGUI.studioBar.selectProject(studio)
    win = nwGUI.studioMaps.show()
    assert win.view is not None, maps.available()
    qtbot.waitUntil(lambda: win.loaded, timeout=GENERATE_MS)
    qtbot.waitUntil(lambda: _js(qtbot, win, "window.__studioMaps || 0") >= 1, timeout=GENERATE_MS)
    return win


def _saveMap(qtbot, win: maps.MapsWindow, target: Path) -> None:
    win.askSavePath = lambda suggested: target
    with qtbot.waitSignal(win.saved, timeout=GENERATE_MS):
        _js(qtbot, win, CTRL_S)


@needsAzgaar
def testW8_GeneratesAndSavesOffline(qtbot, nwGUI: GuiMain, studio: Path):
    """QW8.1: with every outside request blocked, Azgaar generates a map and saves it to World\\."""
    win = _maps(qtbot, nwGUI, studio)
    assert all(not u.startswith(("azgaar:", "data:", "blob:")) for u in win.blocked)
    seed = _js(qtbot, win, "String(window.__studioMap.seed)")
    assert seed
    target = studio / "World" / "Ember.map"
    _saveMap(qtbot, win, target)
    assert target.is_file() and target.stat().st_size > 10000
    assert seed in target.read_text(encoding="utf-8", errors="replace").splitlines()[0]

    # a save outside the project is refused
    outside = studio.parent.parent / "elsewhere.map"
    win.askSavePath = lambda suggested: outside
    msgs: list[str] = []
    win.status.connect(msgs.append)
    _js(qtbot, win, CTRL_S)
    qtbot.waitUntil(lambda: any(m.startswith("Not saved") for m in msgs), timeout=GENERATE_MS)
    assert not outside.exists()
    win.close()


@needsAzgaar
def testW8_PlaceOpensItsMap(qtbot, nwGUI: GuiMain, studio: Path):
    """QW8.2: Place -> Open map opens that map."""
    win = _maps(qtbot, nwGUI, studio)
    first = _js(qtbot, win, "String(window.__studioMap.seed)")
    _saveMap(qtbot, win, studio / "World" / "Ember.map")
    win.loaded = False
    win.view.reload()  # a fresh random map replaces it
    qtbot.waitUntil(lambda: win.loaded, timeout=GENERATE_MS)
    qtbot.waitUntil(lambda: (_js(qtbot, win, "window.__studioMaps || 0") or 0) >= 1, timeout=GENERATE_MS)
    assert _js(qtbot, win, "String(window.__studioMap.seed)") != first

    _write(studio / "Lore/places/Emberfall.md",
           "---\ntype: place\nname: Emberfall\nmap: Ember.map\ncontrolled-by: Order of the Grey Lamp\n---\n")
    nwGUI.studio.session.rebuild()
    panel = nwGUI.lorePanel
    panel.openFull("Lore/places/Emberfall.md")
    before = _js(qtbot, win, "window.__studioMaps")
    panel.form.fields["map.open"].click()
    qtbot.waitUntil(lambda: _js(qtbot, win, "window.__studioMaps") > before, timeout=GENERATE_MS)
    assert _js(qtbot, win, "String(window.__studioMap.seed)") == first
    assert not win.openMap("Missing.map")
    win.close()
