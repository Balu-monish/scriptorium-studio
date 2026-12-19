from PyQt6.QtWidgets import QMainWindow, QPlainTextEdit, QToolButton
from PyQt6.QtCore import Qt
from scriptorium.syntaxpanel import SyntaxPanel, ROLE


def setup(qtbot):
    win = QMainWindow()
    qtbot.addWidget(win)
    ed = QPlainTextEdit()
    win.setCentralWidget(ed)
    panel = SyntaxPanel(win, ed)
    win.resize(840, 620)
    win.show()
    win.resizeDocks([panel], [320], Qt.Orientation.Horizontal)
    qtbot.wait(60)
    return win, ed, panel


def tool(panel, label, action):
    item, box = next((i, b) for i, b in panel._examples if i.parent().data(0, ROLE).label == label)
    item.parent().parent().setExpanded(True)
    item.parent().setExpanded(True)
    return next(b for b in box.findChildren(QToolButton) if b.text() == action)


def test_collections(qtbot, monkeypatch):
    win, ed, p = setup(qtbot)
    ed.setPlainText("Mira")
    ed.selectAll()
    from PyQt6.QtWidgets import QApplication
    copied = []
    monkeypatch.setattr(QApplication.clipboard(), "setText", copied.append)
    tool(p, "Bold", "Copy").click()
    assert copied == [p._catalogue["Bold"].example]
    assert ed.toPlainText() == "Mira"
    tool(p, "Bold", "Pin").click()
    p.view.setCurrentText("Pinned")
    assert [e.label for e in p.visibleEntries()] == ["Bold"]
    p.search.setText("bold")
    p.insertTop()
    assert ed.toPlainText() == "**Mira**"
    ed.undo()
    assert ed.toPlainText() == "Mira"
    p.view.setCurrentText("All")
    p.insert(p._catalogue["Italic"])
    p.view.setCurrentText("Recent")
    assert [e.label for e in p.visibleEntries()] == ["Italic", "Bold"]
    p.doubleClick.setChecked(False)
    win2, ed2, q = setup(qtbot)
    assert q.pins == ["Bold"] and q.recent == ["Italic", "Bold"]
    q.view.setCurrentText("Pinned")
    item = q.tree.topLevelItem(0).child(0)
    q._double(item, 0)
    assert item.isExpanded() and not ed2.toPlainText()
    tool(q, "Bold", "Unpin").click()
    assert not q.visibleEntries()
    q.clearRecent()
    assert not q.recent


def test_snippets(qtbot):
    win, ed, p = setup(qtbot)
    text = "### Arrival\n\n@john1 **waited**."
    p.newSnippet()
    p.saveSnippet()
    assert p.form.isVisible()
    p.titleEdit.setText("Arrival")
    p.bodyEdit.setPlainText(text)
    p.saveSnippet()
    assert p.view.currentText() == "Snippets"
    assert p.visibleEntries()[0].example == text
    p.newSnippet()
    p.titleEdit.setText("arrival")
    p.bodyEdit.setPlainText("other")
    p.saveSnippet()
    assert p.form.isVisible()
    p.endForm()
    win2, ed2, q = setup(qtbot)
    q.view.setCurrentText("Snippets")
    q.search.setText("john1")
    q.insertTop()
    assert ed2.toPlainText() == text
    ed2.undo()
    assert ed2.toPlainText() == ""
    tool(q, "Arrival", "Edit").click()
    q.titleEdit.setText("Landing")
    q.saveSnippet()
    assert list(q.snippets) == ["Landing"]
    tool(q, "Landing", "Remove").click()
    assert "Landing" in q.snippets
    tool(q, "Landing", "Confirm").click()
    assert not q.snippets
