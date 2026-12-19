import pytest
from tests.scriptorium.test_w4 import studio, _openBook, _openScene


@pytest.mark.gui
def test_library(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    _openBook(w, studio, "B1")
    _openBook(w, studio, "B2")
    handle = _openScene(qtbot, w, studio, "B2", "### Crossing\n\nMira waited.")
    w.studioBar.selectProject(None)
    w.library.present()
    assert w.library.rows.count() == 1
    w.library.search.setText("zzzz")
    w.library.resume()
    assert w.library.isVisible()
    w.library.search.clear()
    w.library.resume()
    assert not w.library.isVisible()
    assert w.studio.bookId == "B2"
    assert w.docEditor.docHandle == handle
    assert "Mira waited" in w.docEditor.toPlainText()
    qtbot.wait(220)


@pytest.mark.gui
def test_views(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    _openBook(w, studio, "B1")
    text = "### Crossing\n\nMira **waited** by the gate.\n\n% private note\n\nNext."
    _openScene(qtbot, w, studio, "B1", text)
    e = w.docEditor
    r = w.reading
    assert r.mode == "Live Preview"
    b = e.document().findBlockByNumber(2)
    def masked():
        return any(f.start == 5 and f.format.fontPointSize() == 1 for f in b.layout().formats())
    assert masked()
    c = e.textCursor()
    c.setPosition(b.position()+3)
    e.setTextCursor(c)
    assert not masked()
    c.setPosition(len(text))
    e.setTextCursor(c)
    assert masked()
    e.insertPlainText("!")
    pos = e.textCursor().position()
    r.choose("Clean")
    qtbot.wait(90)
    clean = r.preview.toPlainText()
    assert "waited" in clean and "Next.!" in clean and "**" not in clean and "private note" not in clean, clean
    r.choose("Source")
    assert not masked()
    assert e.textCursor().position() == pos
    assert e.toPlainText() == text+"!"
    e.undo()
    assert e.toPlainText() == text

@pytest.mark.gui
def test_mentions(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    page = studio / "Lore/characters/Mira.md"
    content = page.read_text(encoding="utf-8").replace("Mi,", "john1,").replace("- Mi\n","- john1\n")
    page.write_text(content, encoding="utf-8")
    _openBook(w, studio, "B1")
    text = "### Crossing\n\n@john1 waited.\n\n\U0001f331 @emberfall, then Kael.\n@char: Mira\n% Mira"
    _openScene(qtbot, w, studio, "B1", text)
    panel = w.lorePanel
    ix = panel.session.index
    assert "john1" in ix.byName, content
    cursor = w.docEditor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    w.docEditor.setTextCursor(cursor)
    qtbot.wait(250)
    assert panel.sceneCast() == [ix.byName[n] for n in ("Mira", "Emberfall", "Kael")]
    assert panel.card.key == ix.byName["Kael"]
    panel.back.click()
    assert panel.card.key == ix.byName["Emberfall"]
    panel.back.click()
    assert panel.card.key == ix.byName["Mira"]
    panel.forward.click()
    assert panel.card.key == ix.byName["Emberfall"]
    assert w.docEditor.textCursor().position() == cursor.position()
    w.reading.choose("Clean")
    clean = w.reading.preview.toPlainText()
    from novelwriter import SHARED
    from novelwriter.formats.tohtml import ToHtml
    html = ToHtml(SHARED.project)
    html.initDocument()
    html.setText(w.docEditor.docHandle, text + "\n\n@unknown still matters.")
    html.tokenizeText()
    html.doConvert()
    assert "Mira waited" in "".join(html._pages)
    assert "@unknown still matters." in "".join(html._pages)
    assert "Mira waited" in clean and "Emberfall" in clean and "@john1" not in clean, clean
    assert w.docEditor.toPlainText() == text

def test_empty_fields_are_local():
    from scriptorium.yamlio import dumpYaml, loadYaml
    data = loadYaml("role:\n", "sample")
    for marker in ("null", "~"):
        assert dumpYaml(data, marker) == f"role: {marker}\n"
        assert dumpYaml(data) == "role:\n"
