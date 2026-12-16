"""Book skeleton: title page, front matter, chapters, scenes and back matter (W5c)."""

from __future__ import annotations

import re

from dataclasses import dataclass, field
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING

from scriptorium.books import spellLang
from scriptorium.yamlio import StudioError

if TYPE_CHECKING:
    from novelwriter.core.project import NWProject

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

SERIES_LINES = {
    "main": "Book $number of $series",
    "spin-off": "A $series story",
    "prequel": "A $series prequel",
    "short": "A $series short story",
}
MAX_CHAPTERS = 200
MAX_SCENES = 50


@dataclass
class BookSpec:
    title: str
    type: str = "main"
    series: str = ""
    number: int = 1
    subtitle: str = ""
    author: str = ""
    dedication: bool = False
    epigraph: bool = False
    prologue: bool = False
    backMatter: bool = False
    chapters: int = 1
    scenes: int = 1
    language: str = "en-GB"


@dataclass
class Doc:
    label: str
    text: str
    children: list[Doc] = field(default_factory=list)


def template(name: str, **values: object) -> str:
    """Fill templates/<name>.md; unknown $names are left as they are."""
    try:
        raw = (TEMPLATES / f"{name}.md").read_text(encoding="utf-8")
    except OSError as e:
        raise StudioError(f"Missing template {name}.md: {e}") from e
    text = Template(raw.replace("\r\n", "\n")).safe_substitute({k: str(v) for k, v in values.items()})
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n\n"


def chapterDoc(n: int, scenes: int) -> Doc:
    label = f"Chapter {n}"
    kids = [Doc(f"Scene {n}.{s}", template("scene", label=f"Scene {n}.{s}")) for s in range(1, scenes + 1)]
    return Doc(label, template("chapter", label=label), kids)


def outline(spec: BookSpec) -> list[Doc]:
    """The documents of a new book, in order."""
    if not spec.title.strip():
        raise StudioError("A title is needed")
    if not 1 <= spec.chapters <= MAX_CHAPTERS or not 0 <= spec.scenes <= MAX_SCENES:
        raise StudioError(f"Chapters must be 1–{MAX_CHAPTERS} and scenes 0–{MAX_SCENES}")
    series = ""
    if spec.series:
        series = Template(SERIES_LINES.get(spec.type, "")).safe_substitute(series=spec.series, number=spec.number)
    docs = [Doc("Title Page", template(
        "title-page",
        title=spec.title,
        subtitle=f">> _{spec.subtitle}_ <<" if spec.subtitle else "",
        series=series,
        author=spec.author or "Author Name",
    ))]
    if not series:
        docs[0].text = docs[0].text.replace(">>  <<\n\n", "")
    if spec.dedication:
        docs.append(Doc("Dedication", template("dedication")))
    if spec.epigraph:
        docs.append(Doc("Epigraph", template("epigraph")))
    if spec.prologue:
        docs.append(Doc("Prologue", template("prologue")))
    docs += [chapterDoc(n, spec.scenes) for n in range(1, spec.chapters + 1)]
    if spec.backMatter:
        docs.append(Doc("Acknowledgements", template("acknowledgements")))
        docs.append(Doc("About the Author", template("about-the-author", author=spec.author or "the author")))
    return docs


def buildSkeleton(folder: Path, spec: BookSpec) -> Path:
    """Create a novelWriter project in an empty folder from the outline."""
    from novelwriter import CONFIG
    from novelwriter.core.project import NWProject
    from novelwriter.core.storage import ProjectStorageCreate
    from novelwriter.enum import nwItemClass

    docs = outline(spec)
    project = NWProject()
    status = project.storage.createNewProject(folder)
    if status != ProjectStorageCreate.READY:
        raise StudioError(f"novelWriter could not create a project in {folder} ({status.name})")
    project.data.setUuid(None)
    project.data.setName(spec.title)
    project.data.setAuthor(spec.author)
    project.data.setLanguage(CONFIG.guiLocale, CONFIG.rtlMode)
    project.data.setSpellCheck(True)
    project.data.setSpellLang(spellLang(spec.language))
    project.setDefaultStatusImport()
    project.session.startSession()
    root = project.newRoot(nwItemClass.NOVEL)

    def add(doc: Doc, parent: str) -> None:
        handle = project.newFile(doc.label, parent)
        if handle is None or not project.storage.getDocument(handle).writeDocument(doc.text):
            raise StudioError(f"Could not write {doc.label} in {folder}")
        for child in doc.children:
            add(child, handle)

    try:
        for doc in docs:
            add(doc, root)
        project.newRoot(nwItemClass.ARCHIVE)
        _ = project.tree.trash
        project.index.rebuild()
        if not project.saveProject():
            raise StudioError(f"Could not save the novelWriter project in {folder}")
    except StudioError:
        project.storage.closeSession()
        raise
    project.closeProject()
    return folder


CHAPTER_LABEL = re.compile(r"Chapter (\d+)")
CHAPTER_HEADING = re.compile(r"^##!? Chapter (\d+)\s*$", re.MULTILINE)


def isNumberedChapter(text: str) -> bool:
    return re.search(r"^## ", text, re.MULTILINE) is not None


def chapterNumbers(label: str, text: str) -> list[int]:
    """Chapter numbers a document uses, in its tree label or its heading."""
    nums = [int(m.group(1)) for m in CHAPTER_HEADING.finditer(text)]
    if m := CHAPTER_LABEL.fullmatch(label.strip()):
        nums.append(int(m.group(1)))
    return nums


def addChapter(project: NWProject, scenes: int = 1) -> str | None:
    """Add the next numbered chapter (with scenes) to an open novelWriter project.

    Its number is one more than any chapter number already used (as a count, a label
    or a heading). It goes after the last chapter in the first novel root, or at the
    end of that root if there is none. Returns the chapter handle; raises StudioError
    (and removes what it added) if a document cannot be written.
    """
    from novelwriter.enum import nwItemClass

    root = project.tree.findRoot(nwItemClass.NOVEL)
    node = project.tree.nodes.get(root) if root else None
    if node is None:
        return None
    last = -1
    count = 0
    used: list[int] = []
    for i, child in enumerate(node.children):
        if not child.item.isFileType():
            continue
        text = project.storage.getDocumentText(child.item.itemHandle)
        nums = chapterNumbers(child.item.itemName, text)
        numbered = isNumberedChapter(text)
        if numbered or nums:
            last = i
            count += numbered
            used += nums
    doc = chapterDoc(max([count, *used]) + 1, max(0, min(scenes, MAX_SCENES)))
    added: list[str] = []

    def add(d: Doc, parent: str, pos: int) -> str:
        handle = project.newFile(d.label, parent, pos)
        if handle is None:
            raise StudioError(f"Could not add {d.label}")
        added.append(handle)
        if not project.storage.getDocument(handle).writeDocument(d.text):
            raise StudioError(f"Could not write {d.label}")
        project.index.reIndexHandle(handle)
        for c in d.children:
            add(c, handle, -1)
        return handle

    try:
        handle = add(doc, root, last + 1 if last >= 0 else -1)
    except StudioError:
        for h in reversed(added):
            project.removeItem(h)
        raise
    project.tree.refreshItems(added)
    return handle
