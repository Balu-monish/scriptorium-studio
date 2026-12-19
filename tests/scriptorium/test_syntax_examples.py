from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMainWindow, QPlainTextEdit, QPushButton
from scriptorium.syntaxpanel import SyntaxPanel, CATALOGUE, ROLE


def test_examples(qtbot):
    win = QMainWindow()
    qtbot.addWidget(win)
    editor = QPlainTextEdit()
    win.setCentralWidget(editor)
    panel = SyntaxPanel(win, editor)
    win.resize(760, 580)
    win.show()
    win.resizeDocks([panel], [300], Qt.Orientation.Horizontal)
    tree = panel.tree
    qtbot.wait(50)
    assert len(panel._examples) == 55
    assert all(e.example and e.result for group in CATALOGUE.values() for e in group)
    editor.setPlainText("Mira")
    editor.selectAll()
    top = tree.topLevelItem(1)
    top.setExpanded(True)
    bold = top.child(1)
    qtbot.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualItemRect(bold).center())
    qtbot.wait(40)
    assert top.isExpanded() and bold.isExpanded()
    assert editor.toPlainText() == "Mira"
    box = tree.itemWidget(bold.child(0), 0)
    assert box.isVisible()
    button = box.findChild(QPushButton)
    assert button.isVisible() and box.rect().contains(button.geometry())
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert editor.toPlainText() == "**Mira**"
    editor.undo()
    assert editor.toPlainText() == "Mira"
    panel.search.setText("whispered")
    assert [e.label for e in panel.visibleEntries()] == ["Italic"]
    panel.search.clear()
    panel.search.setText("Grammar help")
    panel.insertTop()
    assert tree.topLevelItem(7).child(2).isExpanded()
    panel.search.clear()
    for item, box in panel._examples:
        entry = item.parent().data(0, ROLE)
        assert bool(box.findChild(QPushButton)) == (entry.kind != "help")
        item.parent().parent().setExpanded(True)
        item.parent().setExpanded(True)
        assert item.parent().parent().isExpanded()
        editor.setPlainText("Mira")
        editor.selectAll()
        tree.setCurrentItem(item.parent())
        qtbot.keyClick(tree, Qt.Key.Key_Return)
        assert (editor.toPlainText() == "Mira") == (entry.kind == "help")
    assert len(panel.visibleEntries()) == 55
