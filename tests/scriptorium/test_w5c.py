"""Scriptorium W5c: book skeleton (New book dialog, templates, Add chapter)."""

from __future__ import annotations

from pathlib import Path

import pytest

from novelwriter import SHARED
from novelwriter.core.document import ProjectDocument
from novelwriter.core.project import NWProject
from novelwriter.guimain import GuiMain

from scriptorium.books import documentOrder, documentTitles
from scriptorium.project import Project
from scriptorium.skeleton import BookSpec, buildSkeleton, outline, template
from scriptorium.studiobar import NewBookDialog
from scriptorium.yamlio import StudioError
from tests.scriptorium.test_w4 import _openBook, studio  # noqa: F401 (fixture)


def _labels(docs) -> list[str]:
    out = []
    for d in docs:
        out.append(d.label)
        out += _labels(d.children)
    return out


def _text(folder: Path, label: str) -> str:
    handle = next(h for h, t in documentTitles(folder).items() if t == label)
    return (folder / "content" / f"{handle}.md").read_text(encoding="utf-8")


def testW5c_OutlineMinimal():
    docs = outline(BookSpec("Ember", series="MySeries"))
    assert _labels(docs) == ["Title Page", "Chapter 1", "Scene 1.1"]
    title = docs[0].text
    assert "#! Ember" in title
    assert ">> Book 1 of MySeries <<" in title
    assert "**By Author Name**" in title
    assert "\n\n\n" not in title


def testW5c_OutlineEverything():
    spec = BookSpec(
        "Kael's Road", type="spin-off", series="MySeries", subtitle="A road story", author="M. Writer",
        dedication=True, epigraph=True, prologue=True, backMatter=True, chapters=2, scenes=3,
    )
    docs = outline(spec)
    assert _labels(docs) == [
        "Title Page", "Dedication", "Epigraph", "Prologue",
        "Chapter 1", "Scene 1.1", "Scene 1.2", "Scene 1.3",
        "Chapter 2", "Scene 2.1", "Scene 2.2", "Scene 2.3",
        "Acknowledgements", "About the Author",
    ]
    assert ">> _A road story_ <<" in docs[0].text
    assert ">> A MySeries story <<" in docs[0].text
    assert "**By M. Writer**" in docs[0].text
    assert docs[3].text.startswith("##! Prologue\n")
    scene = docs[4].children[0].text
    assert scene.startswith("### Scene 1.1\n")
    for key in ("%Synopsis:", "%Story.Goal:", "%Story.Conflict:", "%Story.Outcome:"):
        assert key in scene
    assert "@pov" not in scene and "@char" not in scene
    assert docs[4].text.startswith("## Chapter 1\n")
    assert "M. Writer" in docs[-1].text


@pytest.mark.parametrize(("type_", "line"), [
    ("main", "Book 2 of S"), ("spin-off", "A S story"), ("prequel", "A S prequel"), ("short", "A S short story"),
])
def testW5c_SeriesLineByType(type_, line):
    assert f">> {line} <<" in outline(BookSpec("T", type=type_, series="S", number=2))[0].text


def testW5c_NoSeriesNoEmptyLine():
    assert ">>  <<" not in outline(BookSpec("T"))[0].text


def testW5c_OutlineRejects():
    with pytest.raises(StudioError):
        outline(BookSpec("  "))
    with pytest.raises(StudioError):
        outline(BookSpec("T", chapters=0))
    with pytest.raises(StudioError):
        outline(BookSpec("T", scenes=51))
    with pytest.raises(StudioError):
        template("no-such-template")


def testW5c_ZeroScenes():
    assert _labels(outline(BookSpec("T", chapters=2, scenes=0))) == ["Title Page", "Chapter 1", "Chapter 2"]


def testW5c_TemplateKeepsUnknownDollars():
    assert "$author" in template("title-page", title="X")


def testW5c_BuildSkeleton(mockGUIwithTheme, tmp_path: Path):
    folder = tmp_path / "B1 - Ember"
    folder.mkdir()
    buildSkeleton(folder, BookSpec("Ember", series="S", prologue=True, chapters=2, scenes=2, author="A"))
    titles = documentTitles(folder)
    assert [titles[h] for h in documentOrder(folder)] == [
        "Title Page", "Prologue", "Chapter 1", "Scene 1.1", "Scene 1.2", "Chapter 2", "Scene 2.1", "Scene 2.2",
    ]
    assert "\n### Scene 2.2\n" in _text(folder, "Scene 2.2")
    project = NWProject()
    assert project.openProject(folder)
    assert project.data.name == "Ember"
    assert project.data.author == "A"
    assert project.data.spellCheck
    assert project.data.spellLang == "en_GB"
    project.closeProject()


def testW5c_BuildSkeletonNotEmpty(mockGUIwithTheme, tmp_path: Path):
    (tmp_path / "x.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(StudioError):
        buildSkeleton(tmp_path, BookSpec("T"))
    assert (tmp_path / "x.txt").read_text(encoding="utf-8") == "keep"


@pytest.mark.gui
def testW5c_DialogAndAddChapter(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    bar = nwGUI.studioBar
    bar.selectProject(studio)
    assert not bar.addChapterButton.isEnabled()

    dlg = NewBookDialog(bar.session.project, None, bar)
    dlg.title.setText("Cinders")
    dlg.subtitle.setText("Second fire")
    dlg.author.setText("M. Writer")
    dlg.prologue.setChecked(True)
    dlg.backMatter.setChecked(True)
    dlg.chapters.setValue(2)
    dlg.scenes.setValue(2)
    assert dlg.bookId.text() == "B3"
    dlg._ok()
    assert dlg.result() == 1
    folder = Project(studio).bookFolder("B3")
    titles = documentTitles(folder)
    assert [titles[h] for h in documentOrder(folder)] == [
        "Title Page", "Prologue", "Chapter 1", "Scene 1.1", "Scene 1.2", "Chapter 2", "Scene 2.1", "Scene 2.2",
        "Acknowledgements", "About the Author",
    ]
    title = _text(folder, "Title Page")
    assert ">> Book 3 of MySeries <<" in title and ">> _Second fire_ <<" in title

    _openBook(nwGUI, studio, "B3")
    bar.refreshBooks()
    assert bar.addChapterButton.isEnabled()
    handle = bar.addChapter()
    assert handle
    tree = SHARED.project.tree
    root = tree[handle].itemParent
    labels = [c.item.itemName for c in tree.nodes[root].children]
    assert labels == [
        "Title Page", "Prologue", "Chapter 1", "Chapter 2", "Chapter 3", "Acknowledgements", "About the Author",
    ]
    assert [c.item.itemName for c in tree.nodes[handle].children] == ["Scene 3.1"]
    assert SHARED.project.storage.getDocumentText(handle).startswith("## Chapter 3\n")
    assert nwGUI.projView.projTree.getSelectedHandle() == handle


@pytest.mark.gui
def testW5c_DialogErrors(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    bar = nwGUI.studioBar
    bar.selectProject(studio)
    dlg = NewBookDialog(bar.session.project, None, bar)
    dlg._ok()
    assert dlg.result() == 0
    assert "title" in dlg.error.text()
    assert Project(studio).book("B3") is None


# QA 2026-12-16-8be9075..fcaf6fe


def _dialog(nwGUI: GuiMain, proj: Path, title: str = "Cinders", bookId: str | None = None) -> NewBookDialog:
    bar = nwGUI.studioBar
    bar.selectProject(proj)
    dlg = NewBookDialog(bar.session.project, None, bar)
    dlg.title.setText(title)
    if bookId is not None:
        dlg.bookId.setText(bookId)
    return dlg


def _unchanged(proj: Path, books: str) -> None:
    assert (proj / "books.yaml").read_text(encoding="utf-8") == books
    assert sorted(p.name for p in (proj / "Books").iterdir()) == ["B1 - Ember", "B2 - Ash", "S1 - Kael's Road"]
    assert [b["id"] for b in Project(proj).books] == ["B1", "S1", "B2"]


@pytest.mark.gui
@pytest.mark.parametrize("broken", ["write", "save"])
def testW5c_QA_BuildFailureRollsBack(qtbot, monkeypatch, nwGUI: GuiMain, studio: Path, broken: str):  # noqa: F811
    """High: a failed write or save is shown, and nothing is kept."""
    books = (studio / "books.yaml").read_text(encoding="utf-8")
    if broken == "write":
        monkeypatch.setattr(ProjectDocument, "writeDocument", lambda *a, **k: False)
    else:
        monkeypatch.setattr(NWProject, "saveProject", lambda *a, **k: False)
    dlg = _dialog(nwGUI, studio)
    dlg._ok()
    assert dlg.result() == 0
    assert "could not be made" in dlg.error.text()
    _unchanged(studio, books)
    monkeypatch.undo()
    dlg._ok()
    assert dlg.result() == 1
    assert Project(studio).book("B3") is not None


@pytest.mark.gui
def testW5c_QA_AddChapterWriteFailure(qtbot, monkeypatch, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """High: Add chapter reports a failed write and leaves the tree as it was."""
    dlg = _dialog(nwGUI, studio)
    dlg._ok()
    _openBook(nwGUI, studio, "B3")
    bar = nwGUI.studioBar
    root = next(h for h, _ in SHARED.project.tree.iterRoots(None))
    before = [c.item.itemName for c in SHARED.project.tree.nodes[root].children]
    count = len(SHARED.project.tree)
    messages = []
    nwGUI.studio.message.connect(messages.append)
    monkeypatch.setattr(ProjectDocument, "writeDocument", lambda *a, **k: False)
    assert bar.addChapter() is None
    assert messages and messages[-1].startswith("Chapter not added")
    assert [c.item.itemName for c in SHARED.project.tree.nodes[root].children] == before
    assert len(SHARED.project.tree) == count


@pytest.mark.gui
@pytest.mark.parametrize(("bookId", "title"), [("", "Ember"), ("  ", "Ember"), ("B/3", "Ember"), ("B3", "Part: One"),
                                              ("B3", "Ends with a dot."), ("B3", 'A "quoted" title')])
def testW5c_QA_BadIdOrTitleRejected(qtbot, nwGUI: GuiMain, studio: Path, bookId: str, title: str):  # noqa: F811
    """High and Medium: blank or unsafe ids and titles are refused before anything is written."""
    books = (studio / "books.yaml").read_text(encoding="utf-8")
    dlg = _dialog(nwGUI, studio, title, bookId)
    dlg._ok()
    assert dlg.result() == 0
    assert dlg.error.text()
    _unchanged(studio, books)
    assert [b["id"] for b in nwGUI.studioBar.session.project.books] == ["B1", "S1", "B2"]


def testW5c_QA_AddBookChecks(tmp_path: Path):
    p = tmp_path / "S"
    p.mkdir()
    (p / "project.yaml").write_text("title: S\n", encoding="utf-8")
    (p / "books.yaml").write_text("books:\n", encoding="utf-8")
    project = Project(p)
    for bookId, title in (("", "T"), ("B1", "  "), ("B1", "a<b"), ("B1", "a?"), ("-x", "T")):
        with pytest.raises(StudioError):
            project.addBook(bookId, title)
    assert project.books == []
    assert not (p / "Books").exists()
    project.addBook("B1", "  Ember ")
    project.removeBook("B1")
    assert Project(p).books == []
    assert (p / "Books" / "B1 - Ember").is_dir()


@pytest.mark.gui
def testW5c_QA_ChapterNumbersDoNotCollide(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """Medium: a chapter turned unnumbered still holds its number."""
    dlg = _dialog(nwGUI, studio)
    dlg.chapters.setValue(2)
    dlg.backMatter.setChecked(True)
    dlg._ok()
    _openBook(nwGUI, studio, "B3")
    tree = SHARED.project.tree
    root = next(h for h, _ in tree.iterRoots(None))
    first = next(c.item.itemHandle for c in tree.nodes[root].children if c.item.itemName == "Chapter 1")
    doc = SHARED.project.storage.getDocument(first)
    assert doc.writeDocument("##! Interlude\n\n")
    SHARED.project.index.reIndexHandle(first)
    handle = nwGUI.studioBar.addChapter()
    assert tree[handle].itemName == "Chapter 3"
    assert [c.item.itemName for c in tree.nodes[root].children] == [
        "Title Page", "Chapter 1", "Chapter 2", "Chapter 3", "Acknowledgements", "About the Author",
    ]


@pytest.mark.gui
@pytest.mark.parametrize(("bookId", "title"), [("b1", "Ember"), ("b1", "Other"), ("s1", "Other")])
def testW5c_DV_IdDiffersOnlyByCase(qtbot, nwGUI: GuiMain, studio: Path, bookId: str, title: str):  # noqa: F811
    """Developer verification 18 Dec: b1 next to B1 could share B1's folder on Windows."""
    books = (studio / "books.yaml").read_text(encoding="utf-8")
    before = sorted(p.name for p in (studio / "Books" / "B1 - Ember").rglob("*"))
    dlg = _dialog(nwGUI, studio, title, bookId)
    dlg._ok()
    assert dlg.result() == 0
    assert "already exists" in dlg.error.text()
    _unchanged(studio, books)
    assert sorted(p.name for p in (studio / "Books" / "B1 - Ember").rglob("*")) == before
    with pytest.raises(StudioError, match="already exists"):
        Project(studio).addBook(bookId, title)
