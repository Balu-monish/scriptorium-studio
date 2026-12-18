"""Scriptorium W2: lore core and project model (QW2.1-QW2.6)."""

from __future__ import annotations

import shutil

from pathlib import Path

import pytest

from scriptorium.index import LoreIndex
from scriptorium.lore import LorePage, newPage
from scriptorium.project import Project, Settings, discoverProjects
from scriptorium.yamlio import StudioError, writeText

MIRA = """\
---
type: character
name: Mira
aliases: [Mi, the Ashwoman]
role:
want:
need:
motivation:
fear:   # fill in later
flaw:
secret: "She started the fire"
voice:
tone-with-others:
arc-start:
arc-end:
relationships:
  - {to: Kael, kind: sister}
faction: Order of the Grey Lamp
home: Emberfall
portrait: assets/mira.png
first-appearance:
unknown-field: kept
---
Free notes…

## Changes by book
- B2: five years older; lost her left hand.
"""

KAEL = """\
---
type: character
name: Kael
aliases: []
relationships:
---
Brother.
"""

ORDER = """\
---
type: faction
name: Order of the Grey Lamp
leader: Kael
allies: []
---
"""

EMBERFALL = """\
---
type: place
name: Emberfall
controlled-by: Order of the Grey Lamp
---
"""

PROJECT = """\
title: MySeries
language: en-GB
status: drafting   # draft | revising
goal-words: 300000
"""

BOOKS = """\
books:
  - id: B1
    title: Ember
    type: main            # main | spin-off | prequel | short
    parent: null
    order: 1
    goal-words: 90000
    deadline: 2027-09-30
"""


def _write(path: Path, text: str, nl: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", nl).encode("utf-8"))


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    p = tmp_path / "Projects" / "MySeries"
    _write(p / "project.yaml", PROJECT)
    _write(p / "books.yaml", BOOKS)
    _write(p / "Lore/characters/Mira.md", MIRA)
    _write(p / "Lore/characters/Kael.md", KAEL)
    _write(p / "Lore/factions/Order of the Grey Lamp.md", ORDER)
    _write(p / "Lore/places/Emberfall.md", EMBERFALL)
    _write(p / "Books/B1 - Ember/content/0000000000abc.nwd", "### Scene\n\nMira saw the Ashwoman in Emberfall.\n% Kael in a comment\n")
    return p


# QW2.1

@pytest.mark.parametrize("nl,bom", [("\n", ""), ("\r\n", ""), ("\r\n", "\ufeff")])
def testLore_RoundTripByteIdentical(tmp_path: Path, nl: str, bom: str):
    path = tmp_path / "Lore/characters/Mira.md"
    _write(path, bom + MIRA, nl)
    before = path.read_bytes()
    page = LorePage(path, tmp_path)
    page.save()
    assert path.read_bytes() == before
    page.touch()  # force a full re-dump
    page.save()
    assert path.read_bytes() == before


def testLore_EditChangesOneLine(tmp_path: Path):
    path = tmp_path / "Mira.md"
    _write(path, MIRA, "\r\n")
    page = LorePage(path, tmp_path)
    page.set("role", "healer")
    page.save()
    after = path.read_bytes().decode("utf-8").split("\r\n")
    diff = [(a, b) for a, b in zip(MIRA.split("\n"), after) if a != b]
    assert diff == [("role:", "role: healer")]
    assert LorePage(path, tmp_path).get("unknown-field") == "kept"


def testProject_RoundTripByteIdentical(proj: Path):
    before = {n: (proj / n).read_bytes() for n in ("project.yaml", "books.yaml")}
    Project(proj).save()
    assert {n: (proj / n).read_bytes() for n in before} == before


def testLore_NewPage(proj: Path):
    page = newPage(proj, "event", "The Burning")
    assert page.path == proj / "Lore/events/The Burning.md"
    assert page.type == "event" and page.get("who") == []
    before = page.path.read_bytes()
    page.touch()
    page.save()
    assert page.path.read_bytes() == before
    with pytest.raises(StudioError):
        newPage(proj, "event", "The Burning")


# QW2.2

@pytest.mark.gui
def testWatcher_EditInTextEditor(qtbot, proj: Path):
    from scriptorium.watcher import LoreWatcher

    index = LoreIndex(Project(proj))
    watcher = LoreWatcher(index)
    assert index.find("Kaelo") is None

    with qtbot.waitSignal(watcher.indexChanged, timeout=2000):
        _write(proj / "Lore/characters/Kael.md", KAEL.replace("aliases: []", "aliases: [Kaelo]"))
    assert index.find("Kaelo").name == "Kael"

    with qtbot.waitSignal(watcher.indexChanged, timeout=2000):
        _write(proj / "Lore/places/Ashford.md", "---\ntype: place\nname: Ashford\n---\n")
    assert index.find("Ashford") is not None

    with qtbot.waitSignal(watcher.indexChanged, timeout=2000):
        (proj / "Lore/places/Ashford.md").unlink()
    assert index.find("Ashford") is None


# QW2.3

def testIndex_Rename(proj: Path):
    index = LoreIndex(Project(proj))
    assert index.broken() == []
    newKey = index.rename("Lore/characters/Kael.md", "Kaelen")
    assert newKey == "Lore/characters/Kaelen.md"
    assert not (proj / "Lore/characters/Kael.md").exists()
    assert index.find("Kael") is None
    assert index.find("Kaelen").path.name == "Kaelen.md"
    assert index.broken() == []
    assert index.find("Mira").get("relationships")[0]["to"] == "Kaelen"
    assert index.find("Order of the Grey Lamp").get("leader") == "Kaelen"
    assert index.find("the Ashwoman").name == "Mira"
    assert "Kaelen" in (proj / "Lore/characters/Mira.md").read_text(encoding="utf-8")

    with pytest.raises(StudioError):
        index.rename(newKey, "Mira")

    newKey = index.rename(index.byName["Order of the Grey Lamp"], "Grey Lamp")
    assert index.find("Mira").get("faction") == "Grey Lamp"
    assert index.find("Emberfall").get("controlled-by") == "Grey Lamp"
    assert index.broken() == []


# QW2.4

def testIndex_BrokenYaml(proj: Path):
    bad = proj / "Lore/characters/Broken.md"
    _write(bad, "---\ntype: character\nname: Broken\naliases: [a, b\nrole: x\n---\n")
    before = bad.read_bytes()
    index = LoreIndex(Project(proj))
    msg = index.errors["Lore/characters/Broken.md"]
    assert "Broken.md" in msg and "line" in msg
    assert "Mira" in index.byName
    with pytest.raises(StudioError):
        index.rename("Lore/characters/Kael.md", "Kaelen")
    assert bad.read_bytes() == before
    assert (proj / "Lore/characters/Kael.md").exists()


def testLore_ExternalChangeNotOverwritten(proj: Path):
    path = proj / "Lore/characters/Kael.md"
    page = LorePage(path, proj)
    _write(path, KAEL + "Edited outside.\n")
    page.set("role", "smith")
    with pytest.raises(StudioError):
        page.save()
    assert "Edited outside." in path.read_text(encoding="utf-8")


def testLore_InvalidPages(tmp_path: Path):
    cases = {
        "nofm.md": "Just notes\n",
        "open.md": "---\ntype: character\nname: X\n",
        "notype.md": "---\nname: X\n---\n",
        "noname.md": "---\ntype: place\n---\n",
        "list.md": "---\n- a\n- b\n---\n",
    }
    for name, text in cases.items():
        _write(tmp_path / name, text)
        with pytest.raises(StudioError):
            LorePage(tmp_path / name, tmp_path)


def testWrite_RefusesOutsideRoot(tmp_path: Path):
    with pytest.raises(StudioError):
        writeText(tmp_path / "x.md", "x", "\n", tmp_path / "Projects")


# W2.4 / W2.5

def testIndex_LinksAndRelationships(proj: Path):
    index = LoreIndex(Project(proj))
    mira = index.byName["Mira"]
    kael = index.byName["Kael"]
    order = index.byName["Order of the Grey Lamp"]
    assert {(r.other, r.kind, r.stated) for r in index.relations[mira]} == {(kael, "sister", True)}
    assert {(r.other, r.kind, r.stated) for r in index.relations[kael]} == {(mira, "sister", False)}
    assert {lk.source for lk in index.backlinks(order)} == {mira, index.byName["Emberfall"]}

    tavin = newPage(proj, "character", "Tavin")
    index.rebuild()
    index.addRelationship(mira, tavin.key, "mentor")
    assert {(r.other, r.kind, r.stated) for r in index.relations[tavin.key]} == {(mira, "student", True)}
    assert (mira and tavin.key) and any(
        r.other == tavin.key and r.kind == "mentor" for r in index.relations[mira]
    )
    assert "{to: Tavin, kind: mentor}" in (proj / "Lore/characters/Mira.md").read_text(encoding="utf-8")
    index.addRelationship(mira, tavin.key, "mentor")  # no duplicates
    assert sum(r.other == tavin.key for r in index.relations[mira]) == 1


def testIndex_Appearances(proj: Path):
    index = LoreIndex(Project(proj))
    assert index.appearances[index.byName["Mira"]] == {"B1": ["0000000000abc"]}
    assert index.byName["Emberfall"] in index.appearances
    assert index.byName["Kael"] not in index.appearances  # only in a comment


def testIndex_DuplicateNames(proj: Path):
    _write(proj / "Lore/places/Mira.md", "---\ntype: place\nname: Mira\n---\n")
    index = LoreIndex(Project(proj))
    assert set(index.duplicates["Mira"]) == {"Lore/characters/Mira.md", "Lore/places/Mira.md"}


# W2.1

def testProject_Books(proj: Path):
    p = Project(proj)
    assert p.title == "MySeries" and p.language == "en-GB"
    assert p.bookFolder("B1") == proj / "Books/B1 - Ember"
    p.addBook("S1", "Kael's Road", "spin-off", parent="B1")
    p.addBook("B2", "Ash", "main")
    p.addBook("P1", "Before", "prequel", parent="B1")
    assert [b["id"] for b in p.children("B1")] == ["S1", "P1"]
    assert (proj / "Books/S1 - Kael's Road").is_dir()
    with pytest.raises(StudioError):
        p.addBook("S1", "Dup")
    with pytest.raises(StudioError):
        p.addBook("S2", "X", parent="NOPE")
    with pytest.raises(StudioError):
        p.setParent("B1", "S1")  # cycle
    p.setParent("S1", "B2")  # QW6.4 groundwork: re-parent
    p2 = Project(proj)
    assert p2.book("S1")["parent"] == "B2"
    assert "# main | spin-off | prequel | short" in (proj / "books.yaml").read_text(encoding="utf-8")


def testProject_BadBooks(proj: Path):
    _write(proj / "books.yaml", "books:\n  - id: B1\n  - id: B1\n")
    with pytest.raises(StudioError):
        Project(proj)
    _write(proj / "books.yaml", "books:\n  - id: S1\n    parent: B9\n")
    with pytest.raises(StudioError):
        Project(proj)


# QW2.6

def testSettings_MoveProjectsRoot(proj: Path, tmp_path: Path):
    settings = Settings(tmp_path / "app" / "studio-settings.yaml")
    settings.projectsRoot = proj.parent
    assert discoverProjects(settings.projectsRoot) == [proj.resolve()]

    newRoot = tmp_path / "Moved" / "Projects"
    newRoot.parent.mkdir()
    shutil.move(str(proj.parent), str(newRoot))
    settings.projectsRoot = newRoot

    settings = Settings(tmp_path / "app" / "studio-settings.yaml")
    found = discoverProjects(settings.projectsRoot)
    assert [p.name for p in found] == ["MySeries"]
    index = LoreIndex(Project(found[0]))
    assert index.errors == {} and index.broken() == []
    assert index.find("Mira").path.is_relative_to(newRoot.resolve())
    assert index.appearances[index.byName["Mira"]] == {"B1": ["0000000000abc"]}


def testW2_DV_RebuildReparsesOnlyChangedFiles(proj: Path):
    """QW2.2 at scale: a rebuild re-reads only files that changed or have unsaved edits (18 Dec)."""
    ix = LoreIndex(Project(proj))
    kael, mira = ix.pages["Lore/characters/Kael.md"], ix.pages["Lore/characters/Mira.md"]
    path = proj / "Lore/characters/Kael.md"
    _write(path, path.read_text(encoding="utf-8").replace("name: Kael", "name: Kaelan"))
    ix.rebuild()
    assert ix.pages["Lore/characters/Mira.md"] is mira          # unchanged: reused
    assert ix.pages["Lore/characters/Kael.md"] is not kael      # changed: parsed again
    assert "Kaelan" in ix.byName and "Kael" not in ix.byName
    mira = ix.pages["Lore/characters/Mira.md"]
    mira.set("role", "unsaved edit")
    ix.rebuild()
    assert ix.pages["Lore/characters/Mira.md"] is not mira      # unsaved edit: fresh from disk
    path.unlink()
    ix.rebuild()
    assert "Lore/characters/Kael.md" not in ix.pages and "Lore/characters/Kael.md" not in ix._parsed
