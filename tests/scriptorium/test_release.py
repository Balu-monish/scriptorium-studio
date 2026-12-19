import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QInputMethodEvent, QTextCursor
from PyQt6.QtWidgets import QApplication
from novelwriter import SHARED
from novelwriter.formats.tohtml import ToHtml
from tests.scriptorium.test_w4 import studio, _openBook, _openScene


@pytest.mark.gui
def test_private_titles(nwGUI, studio, qtbot, tmp_path):
    w = nwGUI
    _openBook(w, studio, "B1")
    text = "### SPOILER first secret\n\nMira waited.\n\n###! SPOILER second secret\n\n@kael came home."
    handle = _openScene(qtbot, w, studio, "B1", text)
    w.docPanes.saveDocument()
    html = ToHtml(SHARED.project)
    html.initDocument()
    html.setText(handle, text)
    html.tokenizeText()
    html.doConvert()
    output = "".join(html._pages)
    w.reading.choose("Clean")
    clean = w.reading.preview.toPlainText()
    counts = SHARED.project.index.getCounts(handle)
    print("HTML:", output, "Clean:", clean, "counts:", counts)
    for result in (output, clean):
        assert "SPOILER" not in result
        assert "Mira waited." in result and "Kael came home." in result
    from novelwriter.formats.todocx import ToDocX
    from novelwriter.formats.toodt import ToOdt
    from novelwriter.formats.tomarkdown import ToMarkdown
    from zipfile import ZipFile
    for cls, extension, member in ((ToDocX, "docx", "word/document.xml"),
                                   (ToOdt, "odt", "content.xml"), (ToMarkdown, "md", "")):
        doc = cls(SHARED.project) if cls is ToDocX else cls(SHARED.project, False)
        doc.initDocument()
        doc.setText(handle, text)
        doc.tokenizeText()
        doc.doConvert()
        doc.closeDocument()
        path = tmp_path / ("public."+extension)
        doc.saveDocument(path)
        if member:
            with ZipFile(path) as archive:
                payload = archive.read(member)
                assert all(b"SPOILER" not in archive.read(n) for n in archive.namelist())
        else:
            payload = path.read_bytes()
        assert b"SPOILER" not in payload and b"waited" in payload and b"came home" in payload
    assert counts[1] == 5
    assert w.docEditor.toPlainText() == text


@pytest.mark.gui
def test_wrapped_input(nwGUI, studio, qtbot):
    w = nwGUI
    w.resize(1024, 720)
    _openBook(w, studio, "B1")
    text = "### Crossing\n\n"+"Mira waited. "*90+"**Kael**\n\nHome."
    _openScene(qtbot, w, studio,"B1",text)
    ed = w.docEditor
    cur = ed.textCursor()
    pos = text.index("**")
    cur.setPosition(pos)
    ed.setTextCursor(cur)
    ed.setFocus()
    QApplication.sendEvent(ed, QInputMethodEvent("ka", []))
    assert ed.toPlainText() == text
    event = QInputMethodEvent()
    event.setCommitString("\u304b\U0001f331")
    QApplication.sendEvent(ed,event)
    qtbot.wait(200)
    assert ed.toPlainText() == text[:pos]+"\u304b\U0001f331"+text[pos:]
    assert ed.textCursor().position()==pos+3
    cur = ed.textCursor()
    cur.setPosition(pos+9, QTextCursor.MoveMode.KeepAnchor)
    ed.setTextCursor(cur)
    w.docPanes.viewDocument(ed.docHandle)
    w.toggleFocusMode()
    qtbot.keyClick(ed, Qt.Key.Key_Escape)
    assert not SHARED.focusMode
    assert w.docPanes.splitView.isVisible()
    assert ed.textCursor().selectedText()==cur.selectedText() and cur.hasSelection()
    qtbot.wait(300)
