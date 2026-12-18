"""Scriptorium W6: home screen, dashboard, goals, hours, fixed views, graph (QW6.1-QW6.4)."""

from __future__ import annotations

import datetime as dt
import hashlib

from pathlib import Path

import pytest

from novelwriter import SHARED
from novelwriter.guimain import GuiMain

from scriptorium import views
from scriptorium.graphview import layout
from scriptorium.index import LoreIndex
from scriptorium.project import Project
from scriptorium.stats import Session, ToolingLog, bookSessions, bookWords, pace, projectStats, weeks
from scriptorium.yamlio import StudioError
from tests.scriptorium.test_w2 import _write
from tests.scriptorium.test_w4 import _openBook, _openScene, _project

pytestmark = pytest.mark.gui

TODAY = dt.date(2027, 3, 1)  # a Monday

NWX = """<?xml version='1.0' encoding='utf-8'?>
<novelWriterXML appVersion="26.3" fileVersion="1.6">
  <content items="5">
    <item handle="r1" parent="None" root="r1" order="0" type="ROOT" class="NOVEL"><meta expanded="yes" /></item>
    <item handle="a1" parent="r1" root="r1" order="0" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta wordCount="1200" /></item>
    <item handle="a2" parent="r1" root="r1" order="1" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta wordCount="300" /></item>
    <item handle="n1" parent="r1" root="r1" order="2" type="FILE" class="WORLD" layout="NOTE">
      <meta wordCount="999" /></item>
    <item handle="a3" parent="r1" root="r1" order="3" type="FILE" class="NOVEL" layout="DOCUMENT">
      <meta wordCount="oops" /></item>
  </content>
</novelWriterXML>
"""

SESSIONS = """\
{"type": "initial", "offset": 100}
{"type": "record", "start": "2027-02-22 09:00:00", "end": "2027-02-22 10:30:00", "novel": 600, "notes": 0, "idle": 1800}
not json
{"type": "record", "start": "bad"}
{"type": "record", "start": "2027-03-01 20:00:00", "end": "2027-03-01 21:00:00", "novel": 1400, "notes": 100, "idle": 0}
"""

EVENTS = {
    "Fall of Emberfall": "when: Year 312, spring\nwhere: Emberfall\nwho: [Mira]",
    "The Founding": "when: Year 12",
    "Kael's Birth": "when: 2027-01-05",
    "The Long Night": "when: before the war",
    "Undated": "when:",
}


def _book(folder: Path, nwx: str = NWX, sessions: str | None = SESSIONS) -> None:
    _write(folder / "nwProject.nwx", nwx)
    if sessions is not None:
        _write(folder / "meta/sessions.jsonl", sessions)


@pytest.fixture
def series(tmp_path: Path) -> Path:
    p = _project(tmp_path / "Projects")
    books = (p / "books.yaml").read_text(encoding="utf-8")
    goal = "    order: 1\n    goal-words: 90000\n    deadline: 2027-03-31\n  - id: S1"
    books = books.replace("    order: 1\n  - id: S1", goal, 1)
    _write(p / "books.yaml", books)
    _book(p / "Books/B1 - Ember")
    for name, extra in EVENTS.items():
        _write(p / f"Lore/events/{name}.md", f"---\ntype: event\nname: {name}\n{extra}\n---\n")
    _write(p / "Lore/places/Ashreach.md", "---\ntype: place\nname: Ashreach\nregion: The North\n---\n")
    _write(p / "Lore/places/Old Mill.md", "---\ntype: place\nname: Old Mill\nregion: Emberfall\n---\n")
    return p


# Stats


def testW6_BookWordsLikeNovelWriter(tmp_path: Path):
    _book(tmp_path)
    assert bookWords(tmp_path) == 1500  # documents only; notes and bad numbers skipped
    assert bookWords(tmp_path / "missing") == 0
    assert bookWords(None) == 0


def testW6_SessionsFromNovelWriterLog(tmp_path: Path):
    _book(tmp_path)
    s = bookSessions(tmp_path, "B1")
    assert [(x.words, round(x.hours, 2)) for x in s] == [(500, 1.0), (900, 1.0)]
    assert s[0].book == "B1" and s[0].start == dt.datetime(2027, 2, 22, 9, 0)
    assert bookSessions(tmp_path / "none") == []


def testW6_Pace():
    assert pace(30000, 90000, dt.date(2027, 3, 30), TODAY) == 2000  # 60000 over 30 days
    assert pace(95000, 90000, dt.date(2027, 3, 30), TODAY) == 0
    assert pace(80000, 90000, dt.date(2027, 2, 1), TODAY) == 10000  # overdue: all of it now
    assert pace(1, None, dt.date(2027, 3, 30), TODAY) is None
    assert pace(1, 100, None, TODAY) is None


def testW6_ProjectStats(series: Path):
    st = projectStats(Project(series), today=TODAY)
    assert [(b.id, b.depth, b.words) for b in st.books] == [("B1", 0, 1500), ("S1", 1, 0), ("B2", 0, 0)]
    b1 = st.books[0]
    assert b1.goal == 90000 and b1.deadline == dt.date(2027, 3, 31)
    assert b1.pace == 2855  # 88500 over 31 days
    assert st.goal == 300000 and st.words == 1500
    assert len(st.sessions) == 2
    live = projectStats(Project(series), {"B1": 2000}, TODAY)
    assert live.books[0].words == 2000 and live.words == 2000


def testW6_Weeks():
    s = [
        Session("B1", dt.datetime(2027, 2, 22, 9), dt.datetime(2027, 2, 22, 11), 100, 0),
        Session("B1", dt.datetime(2027, 3, 1, 9), dt.datetime(2027, 3, 1, 10), 100, 1800),
        Session("B1", dt.datetime(2026, 1, 1, 9), dt.datetime(2026, 1, 1, 10), 100, 0),  # too old
    ]
    tooling = [(dt.date(2027, 2, 24), 3.0), (dt.date(2027, 3, 2), 1.5)]
    assert weeks(s, tooling, dt.date(2027, 3, 3)) == [
        (dt.date(2027, 2, 8), 0.0, 0.0),
        (dt.date(2027, 2, 15), 0.0, 0.0),
        (dt.date(2027, 2, 22), 2.0, 3.0),
        (dt.date(2027, 3, 1), 0.5, 1.5),
    ]


def testW6_ToolingLog(tmp_path: Path):
    log = ToolingLog(tmp_path)
    log.add(TODAY, 1.5, "W6 dashboard")
    log.add(TODAY, 2)
    text = (tmp_path / "tooling-hours.yaml").read_text(encoding="utf-8")
    assert "- {date: '2027-03-01', hours: 1.5, note: W6 dashboard}" in text
    assert ToolingLog(tmp_path).entries == [(TODAY, 1.5, "W6 dashboard"), (TODAY, 2.0, "")]
    with pytest.raises(StudioError):
        log.add(TODAY, 0)
    with pytest.raises(StudioError):
        log.add(TODAY, 25)


# Fixed views


def testW6_UnfinishedProfiles(series: Path):
    """QW6.2: pages with empty key fields are listed with what is missing."""
    ix = LoreIndex(Project(series))
    rows = {r.name: r.cells for r in views.unfinished(ix)}
    assert rows["Kael"] == ("character", "role, want, flaw, voice")
    assert rows["Undated"] == ("event", "when, where, who, what")
    _write(series / "Lore/characters/Kael.md",
           "---\ntype: character\nname: Kael\nrole: smith\nwant: peace\nflaw: pride\nvoice: low\n---\n")
    ix.rebuild()
    assert "Kael" not in {r.name for r in views.unfinished(ix)}


def testW6_TimelineInOrder(series: Path):
    """QW6.3: events sorted by when; no number after numbered; empty last."""
    ix = LoreIndex(Project(series))
    assert [r.name for r in views.timeline(ix)] == [
        "The Founding", "Fall of Emberfall", "Kael's Birth", "The Long Night", "Undated",
    ]
    assert views.timeline(ix)[1].cells == ("Year 312, spring", "Emberfall", "Mira")


def testW6_PlacesByRegion(series: Path):
    ix = LoreIndex(Project(series))
    tree = [(d, r.name) for d, r in views.placesByRegion(ix)]
    assert tree == [(0, "The North"), (1, "Ashreach"), (0, "Emberfall"), (1, "Old Mill")]
    _write(series / "Lore/places/Emberfall.md", "---\ntype: place\nname: Emberfall\nregion: Old Mill\n---\n")
    ix.rebuild()  # a cycle: each place still shown once
    names = [r.name for _, r in views.placesByRegion(ix)]
    assert sorted(n for n in names if n in ("Emberfall", "Old Mill")) == ["Emberfall", "Old Mill"]


def testW6_CharactersAndGraph(series: Path):
    ix = LoreIndex(Project(series))
    chars = {r.name: r.cells for r in views.characters(ix)}
    assert chars["Mira"][1:3] == ("Order of the Grey Lamp", "Emberfall")
    nodes, edges = views.graph(ix)
    assert set(nodes) == set(ix.pages)
    pairs = {(ix.pages[e.a].name, ix.pages[e.b].name, e.label) for e in edges}
    assert ("Mira", "Kael", "sister") in pairs
    assert ("Kael", "Mira", "sister") not in pairs  # one edge per relationship
    assert ("Mira", "Order of the Grey Lamp", "faction") in pairs
    pos = layout(nodes, edges)
    assert set(pos) == set(nodes)
    assert layout(nodes, edges) == pos  # deterministic


# In the real window


def _dash(nwGUI: GuiMain, today: dt.date = TODAY):
    dash = nwGUI.dashboard
    dash.today = lambda: today
    return dash


def testW6_ButtonOpensDashboard(qtbot, nwGUI: GuiMain, series: Path, studioSettings: Path):
    from scriptorium.project import Settings

    Settings(studioSettings).projectsRoot = series.parent
    nwGUI.studioBar.selectProject(series)
    dash = _dash(nwGUI)
    dash.button.click()
    assert dash.isVisible()
    home = [dash.home.topLevelItem(i).text(0) for i in range(dash.home.topLevelItemCount())]
    assert home == ["MySeries"]
    assert dash.home.topLevelItem(0).text(2) == "1,500"
    assert dash.totals.text().startswith("<b>MySeries</b>: 1,500 words of 300,000")
    b1 = dash.books.topLevelItem(0)
    assert (b1.text(0), b1.text(2), b1.text(3), b1.text(6)) == ("B1 – Ember", "1,500", "90,000", "2,855")
    assert b1.child(0).text(0) == "S1 – Kael's Road"
    assert dash.sessions.topLevelItemCount() == 2
    assert dash.timeline.topLevelItem(0).text(1) == "The Founding"

    dash.tabs.setCurrentWidget(dash.graph.parent())
    assert len(dash.graph.nodes) == len(nwGUI.studio.session.index.pages)
    key = "Lore/characters/Kael.md"
    dash.openLore(key)
    assert nwGUI.lorePanel.form.key == key

    dash.toolHours.setValue(2.5)
    dash.toolAdd.click()
    assert dash.weeks.topLevelItem(3).text(2) == "2.5"
    assert (series.parent / "tooling-hours.yaml").is_file()
    dash.close()


def testW6_WordsUpdateWithoutEntry(qtbot, nwGUI: GuiMain, series: Path, studioSettings: Path):
    """QW6.1: write 200 words; the dashboard updates with no manual entry."""
    from scriptorium.project import Settings

    Settings(studioSettings).projectsRoot = series.parent
    _openBook(nwGUI, series, "B2")
    dash = _dash(nwGUI)
    dash.show()
    before = dash.books.topLevelItem(1).text(2)
    _openScene(qtbot, nwGUI, series, "B2", "### Scene\n\n" + " ".join(["word"] * 200))
    nwGUI.docPanes.saveDocument()
    qtbot.waitUntil(lambda: dash.books.topLevelItem(1).text(2) != before, timeout=dash._timer.interval() + 2000)
    after = int(dash.books.topLevelItem(1).text(2).replace(",", ""))
    assert after > int(before.replace(",", "") or 0) and after >= 200  # the scene's old words were replaced
    assert SHARED.project.tree.sumCounts()[0] == after
    dash.close()


def testW6_ReparentKeepsManuscript(qtbot, nwGUI: GuiMain, series: Path, studioSettings: Path):
    """QW6.4: re-parent a spin-off: the tree updates; manuscript files untouched."""
    from scriptorium.project import Settings

    Settings(studioSettings).projectsRoot = series.parent
    nwGUI.studioBar.selectProject(series)
    dash = _dash(nwGUI)
    dash.show()
    assert dash.books.topLevelItem(0).child(0).text(0) == "S1 – Kael's Road"

    def digest() -> dict[str, str]:
        return {
            str(f.relative_to(series)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in (series / "Books").rglob("*") if f.is_file()
        }

    before = digest()
    project = nwGUI.studio.session.project
    project.setParent("S1", "B2")
    dash.refreshStats()
    assert dash.books.topLevelItem(0).childCount() == 0
    assert dash.books.topLevelItem(1).child(0).text(0) == "S1 – Kael's Road"
    assert digest() == before
    assert "parent: B2" in (series / "books.yaml").read_text(encoding="utf-8")
    dash.close()


# Developer verification 18 Dec


def testW6_DV_OddValuesInStats(series: Path, tmp_path: Path):
    folder = series / "Books/B1 - Ember"
    _write(folder / "meta/sessions.jsonl",
           '{"type":"record","start":"2027-02-22T09:00:00+05:30","end":"2027-02-22T10:00:00+05:30","novel":5}\n'
           '{"type":"record","start":"2027-02-23 09:00:00","end":"2027-02-23 10:00:00","novel":9}\n')
    books = (series / "books.yaml").read_text(encoding="utf-8")
    _write(series / "books.yaml", books.replace("goal-words: 90000", "goal-words: -5"))
    st = projectStats(Project(series), today=TODAY)
    assert [s.start.tzinfo for s in st.sessions] == [None, None]  # a zone in a hand-edited log is made local
    assert weeks(st.sessions, [], TODAY)
    assert st.books[0].goal is None and st.books[0].progress is None  # a goal must be positive

    _write(series / "books.yaml", books.replace("deadline: 2027-03-31", "deadline: 2027-02-30"))
    with pytest.raises(StudioError, match="YAML error: day is out of range"):
        Project(series)

    _write(tmp_path / "tooling-hours.yaml", "entries: 5\n")
    with pytest.raises(StudioError, match="'entries' must be a list"):
        ToolingLog(tmp_path)
    _write(tmp_path / "tooling-hours.yaml", "entries:\n  - {date: 2027-03-01, hours: nan}\n"
                                            "  - {date: 2027-03-01, hours: -3}\n  - {date: 2027-03-01, hours: 2}\n")
    assert [h for _, h, _ in ToolingLog(tmp_path).entries] == [2.0]
