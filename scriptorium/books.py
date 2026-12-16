"""Books as novelWriter projects inside a Studio project."""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET

from pathlib import Path

from scriptorium.project import Project
from scriptorium.yamlio import StudioError

NWX = "nwProject.nwx"


def isBookProject(folder: Path | None) -> bool:
    return bool(folder and (folder / NWX).is_file())


def _items(folder: Path) -> list[ET.Element]:
    try:
        root = ET.parse(folder / NWX).getroot()
    except (OSError, ET.ParseError):
        return []
    return [el for el in root.iter("item") if el.get("type") == "FILE"]


def documentOrder(folder: Path) -> list[str]:
    """Document handles in project tree order."""
    return [el.get("handle", "") for el in _items(folder)]


def documentTitles(folder: Path) -> dict[str, str]:
    out = {}
    for el in _items(folder):
        name = el.find("name")
        out[el.get("handle", "")] = name.text if name is not None and name.text else ""
    return out


def spellLang(language: str) -> str:
    """'en-GB' -> 'en_GB' (enchant)."""
    return language.replace("-", "_")


def createBook(project: Project, bookId: str) -> Path:
    """Create the novelWriter project for a book listed in books.yaml."""
    from novelwriter.core.coretools import ProjectBuilder

    book = project.book(bookId)
    if book is None:
        raise StudioError(f"No book {bookId}")
    folder = project.bookFolder(bookId) or project.path / "Books" / f"{bookId} - {book['title']}"
    if isBookProject(folder):
        return folder
    if folder.exists() and any(folder.iterdir()):
        raise StudioError(f"{folder} is not empty")
    builder = ProjectBuilder()
    if not builder.buildProject({"name": str(book["title"]), "path": folder, "chapters": 1, "scenes": 1}):
        raise StudioError(f"novelWriter could not create a project in {folder}")
    return folder


def importBook(project: Project, bookId: str, source: Path) -> Path:
    """Copy an existing novelWriter project into a book's (empty) folder."""
    if not isBookProject(source):
        raise StudioError(f"{source} is not a novelWriter project")
    book = project.book(bookId)
    if book is None:
        raise StudioError(f"No book {bookId}")
    folder = project.bookFolder(bookId) or project.path / "Books" / f"{bookId} - {book['title']}"
    if folder.exists() and any(folder.iterdir()):
        raise StudioError(f"{folder} is not empty")
    folder.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name in ("nwProject.lock",):
            continue
        dest = folder / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)
    return folder
