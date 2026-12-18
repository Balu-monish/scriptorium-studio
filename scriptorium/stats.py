"""Word counts, goals, pace and writing hours (W6), read from novelWriter's own files."""

from __future__ import annotations

import datetime as dt
import json
import math
import xml.etree.ElementTree as ET

from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.books import NWX
from scriptorium.project import Project, YamlFile
from scriptorium.yamlio import StudioError

SESSIONS = Path("meta") / "sessions.jsonl"
TOOLING_FILE = "tooling-hours.yaml"


@dataclass(frozen=True)
class Session:
    book: str
    start: dt.datetime
    end: dt.datetime
    words: int   # words added in the session (novel + notes, as novelWriter counts)
    idle: int    # seconds

    @property
    def hours(self) -> float:
        return max((self.end - self.start).total_seconds() - self.idle, 0) / 3600


@dataclass
class BookStat:
    id: str
    title: str
    type: str
    depth: int
    words: int
    goal: int | None
    deadline: dt.date | None
    pace: int | None   # words per day still needed to meet the deadline
    sessions: list[Session] = field(default_factory=list)

    @property
    def progress(self) -> float | None:
        return min(self.words / self.goal, 1.0) if self.goal else None


@dataclass
class ProjectStat:
    path: Path
    title: str
    books: list[BookStat]
    goal: int | None

    @property
    def words(self) -> int:
        return sum(b.words for b in self.books)

    @property
    def progress(self) -> float | None:
        return min(self.words / self.goal, 1.0) if self.goal else None

    @property
    def sessions(self) -> list[Session]:
        return sorted((s for b in self.books for s in b.sessions), key=lambda s: s.start)


def bookWords(folder: Path | None) -> int:
    """Manuscript words in a book, summed like novelWriter does (document layout items)."""
    if folder is None:
        return 0
    try:
        root = ET.parse(folder / NWX).getroot()
    except (OSError, ET.ParseError):
        return 0
    total = 0
    for item in root.iter("item"):
        if item.get("layout") != "DOCUMENT":
            continue
        meta = item.find("meta")
        total += _int(meta.get("wordCount") if meta is not None else None) or 0
    return total


def bookSessions(folder: Path | None, bookId: str = "") -> list[Session]:
    """Writing sessions from novelWriter's meta/sessions.jsonl. Bad lines are skipped."""
    if folder is None:
        return []
    try:
        lines = (folder / SESSIONS).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out: list[Session] = []
    prev: int | None = None
    for line in lines:
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict):
            continue
        if rec.get("type") == "initial":
            prev = _int(rec.get("offset"))
            continue
        if rec.get("type") != "record":
            continue
        try:
            start = _local(dt.datetime.fromisoformat(str(rec["start"])))
            end = _local(dt.datetime.fromisoformat(str(rec["end"])))
        except (KeyError, ValueError):
            continue
        total = (_int(rec.get("novel")) or 0) + (_int(rec.get("notes")) or 0)
        words = total - prev if prev is not None else 0
        prev = total
        out.append(Session(bookId, start, end, words, _int(rec.get("idle")) or 0))
    return out


def pace(words: int, goal: int | None, deadline: dt.date | None, today: dt.date) -> int | None:
    """Words a day needed from today (inclusive) to reach goal by deadline."""
    if not goal or deadline is None:
        return None
    left = max(goal - words, 0)
    days = (deadline - today).days + 1
    return left if days <= 0 else math.ceil(left / days)


def projectStats(
    project: Project, live: dict[str, int] | None = None, today: dt.date | None = None
) -> ProjectStat:
    """live maps a book id to its current words (the book open in the editor)."""
    today = today or dt.date.today()
    live = live or {}
    books = []
    for depth, b in project.tree():
        bookId = str(b["id"])
        folder = project.bookFolder(bookId)
        words = live[bookId] if bookId in live else bookWords(folder)
        goal = _goal(b.get("goal-words"))
        deadline = _date(b.get("deadline"))
        books.append(BookStat(
            bookId, str(b.get("title") or ""), str(b.get("type") or "main"), depth, words,
            goal, deadline, pace(words, goal, deadline, today), bookSessions(folder, bookId),
        ))
    goal = _goal(project.meta.data.get("goal-words")) or (sum(b.goal or 0 for b in books) or None)
    return ProjectStat(project.path, project.title, books, goal)


def weeks(
    sessions: list[Session], tooling: list[tuple[dt.date, float]], today: dt.date, count: int = 4
) -> list[tuple[dt.date, float, float]]:
    """(Monday, writing hours, tooling hours) for the last count weeks, oldest first."""
    monday = today - dt.timedelta(days=today.weekday())
    starts = [monday - dt.timedelta(weeks=i) for i in reversed(range(count))]
    rows = {s: [0.0, 0.0] for s in starts}
    for s in sessions:
        d = s.start.date()
        wk = d - dt.timedelta(days=d.weekday())
        if wk in rows:
            rows[wk][0] += s.hours
    for d, hours in tooling:
        wk = d - dt.timedelta(days=d.weekday())
        if wk in rows:
            rows[wk][1] += hours
    return [(s, round(rows[s][0], 2), round(rows[s][1], 2)) for s in starts]


class ToolingLog:
    """Hours spent on tooling, kept in <Projects root>/tooling-hours.yaml (all projects)."""

    def __init__(self, root: Path) -> None:
        self._file = YamlFile(root / TOOLING_FILE, root)
        data = self._file.data
        if not isinstance(data, CommentedMap):
            raise StudioError(f"{self._file.path}: expected a mapping with 'entries:'")
        if data.get("entries") is None:
            data["entries"] = CommentedSeq()
        elif not isinstance(data["entries"], list):
            raise StudioError(f"{self._file.path}: 'entries' must be a list")

    @property
    def entries(self) -> list[tuple[dt.date, float, str]]:
        out = []
        for e in self._file.data["entries"]:
            if not isinstance(e, dict):
                continue
            d, h = _date(e.get("date")), _float(e.get("hours"))
            if d is not None and h is not None and 0 < h <= 24:  # as add() allows; drops nan and negatives
                out.append((d, h, str(e.get("note") or "")))
        return out

    def add(self, date: dt.date, hours: float, note: str = "") -> None:
        if not 0 < hours <= 24:
            raise StudioError("Hours must be more than 0 and at most 24")
        e = CommentedMap()
        e["date"] = date.isoformat()
        e["hours"] = round(hours, 2)
        if note.strip():
            e["note"] = note.strip()
        e.fa.set_flow_style()
        self._file.data["entries"].append(e)
        self._file.save()


def _int(value: object) -> int | None:
    try:
        return int(str(value).replace(",", "").replace("_", "")) if value not in (None, "") else None
    except ValueError:
        return None


def _goal(value: object) -> int | None:
    """A word goal: a positive whole number, else no goal."""
    n = _int(value)
    return n if n is not None and n > 0 else None


def _local(when: dt.datetime) -> dt.datetime:
    """novelWriter writes local times without a zone; a hand-edited zone is turned into local time."""
    return when.astimezone().replace(tzinfo=None) if when.tzinfo is not None else when


def _float(value: object) -> float | None:
    try:
        return float(str(value)) if value not in (None, "") else None
    except ValueError:
        return None


def _date(value: object) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)) if value not in (None, "") else None
    except ValueError:
        return None
