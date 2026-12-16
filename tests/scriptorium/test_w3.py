"""Scriptorium W3: character designer (QW3.1-QW3.4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QComboBox, QLabel, QLineEdit, QListWidget, QMainWindow, QPlainTextEdit, QTextEdit

from scriptorium.loreform import SAVE_DELAY_MS
from scriptorium.lore import LorePage
from scriptorium.project import Settings
from scriptorium.sidepanel import LorePanel
from tests.scriptorium.test_w2 import KAEL, _write, proj  # noqa: F401 (fixture)

pytestmark = pytest.mark.gui


@pytest.fixture
def panel(qtbot, proj: Path, studioSettings: Path):  # noqa: F811
    Settings(studioSettings).projectsRoot = proj.parent
    main = QMainWindow()
    editor = QTextEdit()
    main.setCentralWidget(editor)
    qtbot.addWidget(main)
    p = LorePanel(main, editor)
    p.refreshProjects(proj.resolve())
    main.show()
    assert p.session.project is not None
    yield p
    p.session.open(None)


def _page(proj: Path, rel: str) -> LorePage:
    return LorePage(proj / rel, proj)


def _items(panel: LorePanel) -> list[str]:
    lw = panel.list.list
    return [lw.item(i).text() for i in range(lw.count())]


def _open(qtbot, panel: LorePanel, name: str) -> None:
    lw = panel.list.list
    for i in range(lw.count()):
        if lw.item(i).text().split("  ·  ")[0] == name:
            panel.list._open(lw.item(i))
            assert panel.stack.currentWidget() is panel.form
            return
    raise AssertionError(f"{name} not in list")


def _wait(qtbot) -> None:
    qtbot.wait(SAVE_DELAY_MS + 150)


def testW3_ListFilterSearch(qtbot, panel: LorePanel, proj: Path):
    assert len(_items(panel)) == 4
    panel.list.typeBox.setCurrentIndex(panel.list.typeBox.findData("character"))
    assert _items(panel) == ["Kael", "Mira"]
    panel.list.typeBox.setCurrentIndex(0)
    panel.list.search.setText("ashw")
    assert _items(panel) == ["Mira  ·  character"]
    panel.list.search.clear()
    with qtbot.waitSignal(panel.session.indexChanged, timeout=2000):
        _write(proj / "Lore/places/Bad.md", "---\ntype: place\nname: [x\n---\n")
    assert any(t.startswith("⚠ Bad.md") for t in _items(panel))


def testW3_FullCharacterNoMarkdown(qtbot, panel: LorePanel, proj: Path):
    """QW3.1: every field filled through the form; the file is valid lore."""
    panel.list.newPage("character")
    form = panel.form
    name = form.fields["name"]
    assert isinstance(name, QLineEdit) and name.text() == "New character"
    name.selectAll()
    qtbot.keyClicks(name, "Tavin")
    name.editingFinished.emit()
    assert (proj / "Lore/characters/Tavin.md").exists()
    assert not (proj / "Lore/characters/New character.md").exists()

    qtbot.keyClicks(form.fields["aliases"], "Tav, the Smith")
    filled = {}
    for field, w in list(form.fields.items()):
        if isinstance(w, (QLineEdit, QPlainTextEdit)) and field not in ("name", "aliases") and "." not in field and field != "notes":
            qtbot.keyClicks(w, f"{field} value")
            filled[field] = f"{field} value"
    faction = form.fields["faction"]
    home = form.fields["home"]
    assert isinstance(faction, QComboBox) and isinstance(home, QComboBox)
    faction.setCurrentText("Order of the Grey Lamp")
    home.setCurrentText("Emberfall")
    qtbot.keyClicks(form.fields["notes"], "Quiet. Burn scars.")
    qtbot.keyClicks(form.fields["changes.B1"], "apprentice smith")
    _wait(qtbot)

    page = _page(proj, "Lore/characters/Tavin.md")
    assert page.aliases == ["Tav", "the Smith"]
    for field, value in filled.items():
        assert page.get(field) == value, field
    assert page.get("faction") == "Order of the Grey Lamp"
    assert page.get("home") == "Emberfall"
    assert page.body.startswith("Quiet. Burn scars.\n\n## Changes by book\n- B1: apprentice smith\n")
    assert panel.session.index.find("Tav").name == "Tavin"
    assert panel.session.index.broken() == []


def testW3_CloseMidEdit(qtbot, panel: LorePanel, proj: Path):
    """QW3.2: closing the window right after typing loses nothing."""
    _open(qtbot, panel, "Kael")
    qtbot.keyClicks(panel.form.fields["role"], "blacksmith")
    notes = panel.form.fields["notes"]
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    qtbot.keyClicks(notes, " Limps.")
    panel.parent().close()
    page = _page(proj, "Lore/characters/Kael.md")
    assert page.get("role") == "blacksmith"
    assert page.body.startswith("Brother. Limps.")


def testW3_RelationshipBothPages(qtbot, panel: LorePanel, proj: Path):
    """QW3.3."""
    panel.list.newPage("character")
    tavin = panel.form.fields["name"]
    tavin.setText("Tavin")
    tavin.editingFinished.emit()
    panel.form.closePage()

    _open(qtbot, panel, "Mira")
    form = panel.form
    form.fields["relationships.who"].setCurrentText("Tavin")
    form.fields["relationships.kind"].setText("mentor")
    form.fields["relationships.add"].click()
    texts = [w.text() for w in form.findChildren(QLabel)]
    assert "Tavin — mentor" in texts
    assert "Kael — sister" in texts
    assert "{to: Tavin, kind: mentor}" in (proj / "Lore/characters/Mira.md").read_text(encoding="utf-8")

    form.closePage()
    _open(qtbot, panel, "Tavin")
    assert "Mira — student" in [w.text() for w in panel.form.findChildren(QLabel)]
    _open(qtbot, panel, "Kael")
    assert "Mira — sister (from their page)" in [w.text() for w in panel.form.findChildren(QLabel)]


def testW3_Portrait(qtbot, panel: LorePanel, proj: Path, tmp_path: Path):
    """QW3.4: portrait shows in the form and in the lore list."""
    src = tmp_path / "face.PNG"
    img = QImage(64, 80, QImage.Format.Format_ARGB32)
    img.fill(QColor("orange"))
    assert img.save(str(src), "PNG")
    _open(qtbot, panel, "Kael")
    panel.form.setPortrait(src)
    assert (proj / "Lore/assets/Kael.png").is_file()
    assert _page(proj, "Lore/characters/Kael.md").get("portrait") == "assets/Kael.png"
    pic = panel.form.fields["portrait"]
    assert isinstance(pic, QLabel) and not pic.pixmap().isNull()
    panel.form.closePage()
    panel.list.refresh()
    lw = panel.list.list
    kael = next(lw.item(i) for i in range(lw.count()) if lw.item(i).text().startswith("Kael"))
    assert not kael.icon().isNull()


def testW3_ExternalEditConflict(qtbot, panel: LorePanel, proj: Path):
    _open(qtbot, panel, "Kael")
    qtbot.keyClicks(panel.form.fields["role"], "smith")
    _write(proj / "Lore/characters/Kael.md", KAEL + "Outside edit.\n")
    panel.form.flush()
    assert panel.form._conflict
    assert "Outside edit." in (proj / "Lore/characters/Kael.md").read_text(encoding="utf-8")
    assert panel.statusLine.text().startswith("Not saved")
    panel.form.flush(force=True)
    assert _page(proj, "Lore/characters/Kael.md").get("role") == "smith"


def testW3_ExternalEditReloadsForm(qtbot, panel: LorePanel, proj: Path):
    _open(qtbot, panel, "Kael")
    with qtbot.waitSignal(panel.session.indexChanged, timeout=2000):
        _write(proj / "Lore/characters/Kael.md", KAEL.replace("aliases: []", "aliases: [Kay]"))
    assert panel.form.fields["aliases"].text() == "Kay"


def testW3_PlaceAndFactionForms(qtbot, panel: LorePanel, proj: Path):
    """W3.5: same engine for other types; linked fields from existing pages."""
    _open(qtbot, panel, "Emberfall")
    ctrl = panel.form.fields["controlled-by"]
    assert isinstance(ctrl, QComboBox)
    assert ctrl.currentText() == "Order of the Grey Lamp"
    ctrl.setCurrentText("")
    _wait(qtbot)
    assert _page(proj, "Lore/places/Emberfall.md").get("controlled-by") is None

    panel.list.newPage("faction")
    panel.form.fields["name"].setText("Ash Guild")
    panel.form.fields["name"].editingFinished.emit()
    panel.form.closePage()
    _open(qtbot, panel, "Order of the Grey Lamp")
    allies = panel.form.fields["allies"]
    assert isinstance(allies, QListWidget)
    item = allies.findItems("Ash Guild", Qt.MatchFlag.MatchExactly)[0]
    item.setCheckState(Qt.CheckState.Checked)
    leader = panel.form.fields["leader"]
    assert leader.currentText() == "Kael"
    _wait(qtbot)
    page = _page(proj, "Lore/factions/Order of the Grey Lamp.md")
    assert list(page.get("allies")) == ["Ash Guild"]
    assert "allies: [Ash Guild]" in page.path.read_text(encoding="utf-8")


def testW3_FollowNovelProject(qtbot, panel: LorePanel, proj: Path):
    panel.refreshProjects()
    panel.projectBox.setCurrentIndex(0)
    assert panel.session.project is None
    panel.followNovelProject(proj / "Books" / "B1 - Ember")
    assert panel.session.project is not None and panel.session.project.path == proj.resolve()


def testW3_BodySplitJoin():
    from scriptorium.session import joinBody, splitBody

    body = "Free notes…\n\n## Changes by book\n- B2: older.\nstray line\n\n## Later\nmore\n"
    notes, changes, rest = splitBody(body)
    assert notes == "Free notes…"
    assert changes == {"B2": "older."}
    assert "stray line" in rest and "## Later\nmore" in rest
    out = joinBody(notes, {**changes, "B1": "young"}, rest)
    assert out.startswith("Free notes…\n\n## Changes by book\n- B2: older.\n- B1: young\nstray line\n")
    assert splitBody("Just notes\n") == ("Just notes\n", {}, "")


def testW3_LockedFileKeepsEdit(qtbot, panel: LorePanel, proj: Path, monkeypatch):
    import os

    import scriptorium.yamlio as yio

    def locked(*a):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(yio.time, "sleep", lambda s: None)
    _open(qtbot, panel, "Kael")
    qtbot.keyClicks(panel.form.fields["role"], "smith")
    with monkeypatch.context() as mp:
        mp.setattr(os, "replace", locked)
        panel.form.flush()
    assert panel.form.page.dirty and not panel.form._conflict
    assert panel.statusLine.text().startswith("Not saved yet")
    assert not (proj / "Lore/characters/Kael.md.tmp").exists()
    _wait(qtbot)  # retry succeeds once the lock is gone
    assert _page(proj, "Lore/characters/Kael.md").get("role") == "smith"
