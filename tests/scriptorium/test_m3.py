import pytest
from tests.scriptorium.test_w4 import studio, _openBook, _openScene


@pytest.mark.gui
def test_history(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    _openBook(w, studio, "B1")
    text = "## Start\n### One\nEmberfall\n### Two\n\U0001f331 Mira met Kael. Mira returned."
    _openScene(qtbot, w, studio, "B1", text)
    p, e = w.lorePanel, w.docEditor
    names = p.session.index.byName
    c = e.textCursor()
    c.movePosition(c.MoveOperation.End)
    e.setTextCursor(c)
    qtbot.wait(260)
    assert p.card.key == names["Mira"]
    assert len(p.mentions) == 2
    p.forward.click()
    assert p.card.key == names["Kael"]
    assert not p.follow.isChecked()
    e.insertPlainText(" Mira.")
    qtbot.wait(260)
    assert p.card.key == names["Kael"]
    p.pin(names["Mira"])
    p.unpin.click()
    qtbot.wait(230)
    assert p.card.key == names["Kael"]
    p.jump.click()
    assert e.textCursor().block().text().index("Kael")+1 == e.textCursor().positionInBlock()
    p.scope.setCurrentIndex(1)
    assert p.sceneCast() == [names[n] for n in ("Emberfall","Mira","Kael")]
    p.back.click()
    p.back.click()
    assert p.card.key == names["Emberfall"]
    p.follow.click()
    assert p.card.key == names["Kael"]
    assert p.follow.isChecked()
    qtbot.wait(300)


@pytest.mark.gui
def test_two_johns(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    for alias in ("john1", "john2"):
        path = studio / "Lore/characters" / (alias+".md")
        path.write_text(f"---\ntype: character\nname: John\naliases: [{alias}]\n---\n", encoding="utf-8")
    _openBook(w, studio, "B1")
    text = "### Crossing\n\nJohn waved at @john2."
    _openScene(qtbot, w, studio, "B1", text)
    p, e = w.lorePanel, w.docEditor
    c = e.textCursor()
    c.setPosition(text.index("John")+2)
    e.setTextCursor(c)
    qtbot.wait(260)
    assert p.resolve.isVisible()
    assert p.resolve.count() == 3
    item = next(i for i in (1,2) if "john1" in p.resolve.itemText(i))
    p.resolve.activated.emit(item)
    assert e.toPlainText().endswith("@john1 waved at @john2.")
    assert p.sceneCast() == ["Lore/characters/john1.md","Lore/characters/john2.md"]
    w.reading.choose("Clean")
    assert "John waved at John." in w.reading.preview.toPlainText()
    w.reading.choose("Source")
    e.undo()
    assert e.toPlainText() == text
    e.redo()
    handle = e.docHandle
    w.docPanes.saveDocument()
    w.studioBar.selectProject(None)
    _openBook(w, studio, "B1")
    assert w.docPanes.openDocument(handle)
    qtbot.wait(250)
    assert e.toPlainText().strip().endswith("@john1 waved at @john2.")
    assert p.sceneCast() == ["Lore/characters/john1.md","Lore/characters/john2.md"]
    assert "@john1" in p.cast.item(0).text()
    assert "@john2" in p.cast.item(1).text()
    w.library.setDelay(300)
    assert p._cursorTimer.interval() == 300
    w.library.setDelay(150)
