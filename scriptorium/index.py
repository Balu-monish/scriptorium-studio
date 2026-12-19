"""Lore index for one project: names, links, relationships, appearances."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.lore import LorePage, fileNameFor
from scriptorium.names import NameMatcher, DIRECTIVE
from scriptorium.project import Project
from scriptorium.schema import INVERSE, TYPES
from scriptorium.yamlio import StudioError


@dataclass(frozen=True)
class Link:
    source: str      # page key
    field: str
    value: str       # name as written
    target: str | None  # page key, None if broken


@dataclass(frozen=True)
class Relation:
    other: str       # page key
    kind: str
    stated: bool     # False if only stated on the other page


def _strings(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v not in (None, "")]
    return [str(value)] if str(value) else []


def inverseKind(kind: str) -> str:
    return INVERSE.get(kind, kind)


class LoreIndex:

    def __init__(self, project: Project) -> None:
        self.project = project
        self.byName: dict[str, str] = {}
        self.appearances: dict[str, dict[str, list[str]]] = {}
        self._scanned: dict[str, str] | None = None
        self._parsed: dict[str, tuple[tuple[int, int], LorePage]] = {}  # key -> (mtime_ns, size), page
        self.rebuild()

    @property
    def root(self) -> Path:
        return self.project.path

    def rebuild(self) -> None:
        self.pages: dict[str, LorePage] = {}
        self.errors: dict[str, str] = {}
        for lt in TYPES.values():
            folder = self.root / "Lore" / lt.folder
            if not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.md")):
                key = path.relative_to(self.root).as_posix()
                try:
                    self.pages[key] = self._load(key, path)
                except (StudioError, UnicodeDecodeError) as e:
                    self.errors[key] = str(e)
        self._parsed = {k: v for k, v in self._parsed.items() if k in self.pages}

        self.byName: dict[str, str] = {}
        self.duplicates: dict[str, list[str]] = {}
        for key, page in self.pages.items():
            for n in [page.name, *page.aliases]:
                if n in self.byName and self.byName[n] != key:
                    self.duplicates.setdefault(n, [self.byName[n]]).append(key)
                else:
                    self.byName[n] = key

        self.links: list[Link] = []
        self.relations: dict[str, list[Relation]] = {k: [] for k in self.pages}
        for key, page in self.pages.items():
            lt = TYPES[page.type]
            for field in lt.links:
                for v in _strings(page.get(field)):
                    self.links.append(Link(key, field, v, self.byName.get(v)))
            for rel in page.get("relationships") or []:
                if not isinstance(rel, dict) or not rel.get("to"):
                    continue
                to, kind = str(rel["to"]), str(rel.get("kind") or "")
                target = self.byName.get(to)
                self.links.append(Link(key, "relationships", to, target))
                if target:
                    self.relations[key].append(Relation(target, kind, True))
        for key, rels in list(self.relations.items()):
            for r in rels:
                if not r.stated:
                    continue
                back = self.relations[r.other]
                if not any(b.other == key for b in back):
                    back.append(Relation(key, inverseKind(r.kind), False))

        self.matcher = NameMatcher(self.byName)
        self.matcher.bind(self)
        if self._scanned != self.byName:
            self.rescanAppearances()

    def _load(self, key: str, path: Path) -> LorePage:
        """Parse a page, or reuse last rebuild's page if the file did not change and has no unsaved edit."""
        try:
            st = path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        cached = self._parsed.get(key)
        if stamp is not None and cached is not None and cached[0] == stamp and not cached[1]._dirty:
            return cached[1]
        page = LorePage(path, self.root)
        if stamp is not None:
            self._parsed[key] = (stamp, page)
        return page

    def broken(self) -> list[Link]:
        return [lk for lk in self.links if lk.target is None]

    def backlinks(self, key: str) -> list[Link]:
        return [lk for lk in self.links if lk.target == key]

    def find(self, name: str) -> LorePage | None:
        key = self.byName.get(name)
        return self.pages.get(key) if key else None

    def names(self) -> list[str]:
        return list(self.byName)

    def rescanAppearances(self) -> None:
        """appearances[key][bookId] = document handles in manuscript order.

        Runs on rebuild only when names changed; call it after manuscript saves.
        """
        from scriptorium.books import documentOrder

        found: dict[str, dict[str, set[str]]] = {}
        orders: dict[str, dict[str, int]] = {}
        for book in self.project.books:
            folder = self.project.bookFolder(str(book["id"]))
            content = folder / "content" if folder else None
            if not content or not content.is_dir():
                continue
            orders[str(book["id"])] = {h: i for i, h in enumerate(documentOrder(folder))} if folder else {}
            for doc in [*content.glob("*.md"), *content.glob("*.nwd")]:  # .md since novelWriter 2.x
                try:
                    text = doc.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                for line in text.splitlines():
                    if line.startswith("%") or DIRECTIVE.match(line):
                        continue
                    for _, _, name in self.matcher.find(line):
                        if name in self.duplicates:
                            continue
                        key = self.byName[name]
                        found.setdefault(key, {}).setdefault(str(book["id"]), set()).add(doc.stem)
        self.appearances = {
            k: {b: sorted(h, key=lambda x: (orders.get(b, {}).get(x, 1 << 30), x)) for b, h in v.items()}
            for k, v in found.items()
        }
        self._scanned = dict(self.byName)

    # Edits (each saves the files it touches, then rebuilds)

    def addRelationship(self, aKey: str, bKey: str, kind: str) -> None:
        a, b = self.pages[aKey], self.pages[bKey]
        if aKey == bKey:
            raise StudioError("A page cannot relate to itself")
        _addRel(a, b.name, kind)
        _addRel(b, a.name, inverseKind(kind))
        a.save()
        b.save()
        self.rebuild()

    def removeRelationship(self, aKey: str, bKey: str) -> None:
        a, b = self.pages[aKey], self.pages[bKey]
        _removeRel(a, b.name)
        _removeRel(b, a.name)
        a.save()
        b.save()
        self.rebuild()

    def rename(self, key: str, newName: str) -> str:
        """Rename a page and every reference to it. Returns the new key."""
        page = self.pages[key]
        old = page.name
        if newName == old:
            return key
        if newName in self.byName and self.byName[newName] != key:
            raise StudioError(f"{newName!r} is already used by {self.byName[newName]}")
        if self.errors:
            raise StudioError("Fix broken lore files before renaming: " + ", ".join(self.errors))

        others = []
        for lk in self.backlinks(key):
            other = self.pages[lk.source]
            if lk.field == "relationships":
                for rel in other.get("relationships") or []:
                    if isinstance(rel, dict) and str(rel.get("to")) == old:
                        rel["to"] = newName
                        other.touch()
            else:
                value = other.get(lk.field)
                if isinstance(value, list):
                    for i, v in enumerate(value):
                        if str(v) == old:
                            value[i] = newName
                            other.touch()
                elif str(value) == old:
                    other.set(lk.field, newName)
            if other is not page and other not in others:
                others.append(other)

        newPath = page.path.with_name(fileNameFor(newName))
        if newPath != page.path and newPath.exists():
            raise StudioError(f"{newPath} already exists")
        oldPath = page.path
        page.set("name", newName)
        page.save(newPath)
        if newPath != oldPath:
            oldPath.unlink()
        for other in others:
            other.save()
        self.rebuild()
        return page.key


def _addRel(page: LorePage, toName: str, kind: str) -> None:
    rels = page.get("relationships")
    if rels is None:
        rels = CommentedSeq()
        page.set("relationships", rels)
    for r in rels:
        if isinstance(r, dict) and str(r.get("to")) == toName:
            if str(r.get("kind") or "") != kind:
                r["kind"] = kind
                page.touch()
            return
    entry = CommentedMap()
    entry["to"] = toName
    entry["kind"] = kind
    entry.fa.set_flow_style()
    rels.append(entry)
    page.touch()


def _removeRel(page: LorePage, toName: str) -> None:
    rels = page.get("relationships") or []
    for i in reversed(range(len(rels))):
        if isinstance(rels[i], dict) and str(rels[i].get("to")) == toName:
            del rels[i]
            page.touch()
