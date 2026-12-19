"""Projects root, project discovery, project.yaml and books.yaml."""

from __future__ import annotations

import os
import re
import sys

from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.yamlio import StudioError, dumpYaml, loadYaml, nullWordOf, readText, writeText

BOOK_TYPES = ("main", "spin-off", "prequel", "short")
BOOK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def appDir() -> Path:
    """app\\ when run from source; the folder of ScriptoriumStudio.exe when packaged (W9)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


SETTINGS_FILE = appDir() / "studio-settings.yaml"


class YamlFile:
    """A YAML file that is rewritten only when its data changed."""

    def __init__(self, path: Path, root: Path) -> None:
        self.path = path
        self.root = root
        if path.exists():
            self._raw, self._nl = readText(path)
            data = loadYaml(self._raw, str(path))
        else:
            self._raw, self._nl, data = "", "\n", None
        self.data: Any = data if data is not None else CommentedMap()
        self._null = nullWordOf(self._raw)
        self._loaded = dumpYaml(self.data, self._null)

    def save(self) -> None:
        """Write only if the data changed since loading or the last save."""
        text = dumpYaml(self.data, self._null)
        if text != self._loaded:
            if (readText(self.path)[0] if self.path.exists() else "") != self._raw:
                raise StudioError(f"{self.path.name} changed outside Studio. Reopen before editing.")
            writeText(self.path, text, self._nl, self.root)
            self._raw = self._loaded = text


class Settings(YamlFile):
    """Studio settings, kept in app\\ (gitignored). SCRIPTORIUM_SETTINGS overrides the path."""

    def __init__(self, path: Path | None = None) -> None:
        path = path or Path(os.environ.get("SCRIPTORIUM_SETTINGS") or SETTINGS_FILE)
        super().__init__(path, path.parent)

    @property
    def projectsRoot(self) -> Path | None:
        value = self.data.get("projects-root")
        return Path(value) if value else None

    @projectsRoot.setter
    def projectsRoot(self, path: Path) -> None:
        self.data["projects-root"] = str(Path(path).resolve())
        self.save()


class Project:

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        if not (self.path / "project.yaml").is_file():
            raise StudioError(f"{path}: not a project (no project.yaml)")
        self.meta = YamlFile(self.path / "project.yaml", self.path)
        books = YamlFile(self.path / "books.yaml", self.path)
        if not isinstance(books.data, CommentedMap):
            raise StudioError(f"{books.path}: expected a mapping with 'books:'")
        if books.data.get("books") is None:
            books.data["books"] = CommentedSeq()
        self._books = books
        self._checkBooks()

    @property
    def title(self) -> str:
        return str(self.meta.data.get("title") or self.path.name)

    @property
    def language(self) -> str:
        return str(self.meta.data.get("language") or "en-GB")

    @property
    def books(self) -> list[CommentedMap]:
        return list(self._books.data["books"])

    def book(self, bookId: str) -> CommentedMap | None:
        return next((b for b in self.books if b.get("id") == bookId), None)

    def children(self, bookId: str | None) -> list[CommentedMap]:
        kids = [b for b in self.books if b.get("parent") == bookId]
        return sorted(kids, key=lambda b: b.get("order") or 0)

    def bookFolder(self, bookId: str) -> Path | None:
        books = self.path / "Books"
        if books.is_dir():
            for d in books.iterdir():
                if d.is_dir() and (d.name == bookId or d.name.startswith(f"{bookId} - ")):
                    return d
        return None

    def newBookFolder(self, bookId: str, title: str) -> Path:
        """The folder addBook makes, after checking the id and title can name it."""
        if not BOOK_ID.fullmatch(bookId or ""):
            raise StudioError("A book id needs letters or digits (and - or _), e.g. B1")
        # Windows folder names ignore case: b1 next to B1 could share a folder
        taken = next((str(b["id"]) for b in self.books if str(b.get("id")).casefold() == bookId.casefold()), None)
        if taken is not None:
            raise StudioError(f"Book id {taken} already exists")
        title = title.strip()
        if not title:
            raise StudioError("A title is needed")
        name = f"{bookId} - {title}"
        if BAD_NAME.search(name) or name.endswith((".", " ")):
            raise StudioError('A title cannot contain < > : " / \\ | ? * or end with a dot')
        return self.path / "Books" / name

    def addBook(self, bookId: str, title: str, type_: str = "main", parent: str | None = None) -> CommentedMap:
        folder = self.newBookFolder(bookId, title)
        if self.book(bookId):
            raise StudioError(f"Book id {bookId} already exists")
        if parent is not None and not self.book(parent):
            raise StudioError(f"Parent book {parent} does not exist")
        if type_ not in BOOK_TYPES:
            raise StudioError(f"Book type must be one of {BOOK_TYPES}")
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise StudioError(f"Could not make {folder}: {e}") from e
        b = CommentedMap()
        b["id"] = bookId
        b["title"] = title.strip()
        b["type"] = type_
        b["parent"] = parent
        b["order"] = len(self.children(parent)) + 1
        self._books.data["books"].append(b)
        try:
            self._books.save()
        except StudioError:
            self._books.data["books"].remove(b)
            raise
        return b

    def removeBook(self, bookId: str) -> None:
        """Take a childless book out of books.yaml (its folder is left alone)."""
        b = self.book(bookId)
        if b is None:
            raise StudioError(f"No book {bookId}")
        if self.children(bookId):
            raise StudioError(f"{bookId} has child books")
        self._books.data["books"].remove(b)
        self._books.save()

    def setParent(self, bookId: str, parent: str | None) -> None:
        b = self.book(bookId)
        if b is None:
            raise StudioError(f"No book {bookId}")
        p = parent
        while p is not None:
            if p == bookId:
                raise StudioError("A book cannot be its own ancestor")
            pb = self.book(p)
            if pb is None:
                raise StudioError(f"No book {p}")
            p = pb.get("parent")
        b["parent"] = parent
        self._books.save()

    def arrange(self, layout: list[tuple[str, str | None]]) -> None:
        """Set parent and order for every book from a depth-first list of (id, parent)."""
        ids = {b["id"] for b in self.books}
        if len(layout) != len(ids) or {i for i, _ in layout} != ids:
            raise StudioError("The arrangement must list every book once")
        counts: dict[str | None, int] = {}
        for bookId, parent in layout:
            b = self.book(bookId)
            assert b is not None
            counts[parent] = counts.get(parent, 0) + 1
            if b.get("parent") != parent:
                b["parent"] = parent
            if b.get("order") != counts[parent]:
                b["order"] = counts[parent]
        self._checkBooks()
        self._books.save()

    def tree(self) -> list[tuple[int, CommentedMap]]:
        """(depth, book) in display order."""
        out: list[tuple[int, CommentedMap]] = []

        def walk(parent: str | None, depth: int) -> None:
            for b in self.children(parent):
                out.append((depth, b))
                walk(b["id"], depth + 1)
        walk(None, 0)
        return out

    def save(self) -> None:
        self.meta.save()
        self._books.save()

    def _checkBooks(self) -> None:
        seen = set()
        for b in self.books:
            if not isinstance(b, dict) or not b.get("id"):
                raise StudioError(f"{self._books.path}: every book needs an id")
            if b["id"] in seen:
                raise StudioError(f"{self._books.path}: duplicate book id {b['id']}")
            seen.add(b["id"])
        for b in self.books:
            if b.get("parent") is not None and b["parent"] not in seen:
                raise StudioError(f"{self._books.path}: book {b['id']} has unknown parent {b['parent']}")


def discoverProjects(root: Path) -> list[Path]:
    """Project folders directly under the Projects root."""
    if not root or not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if (p / "project.yaml").is_file())
