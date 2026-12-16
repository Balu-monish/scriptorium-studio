"""Harper grammar checking off the typing path, with per-project ignores and words."""

from __future__ import annotations

import re

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.project import Project, YamlFile

HARPER_DIALECTS = ("en-GB", "en-US", "en-CA", "en-AU", "en-IN")
BATCH = 25
DELAY_MS = 250
CACHE_MAX = 20000
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")

Hit = tuple[int, int, str, str, list[str]]  # start, end, kind, message, suggestions


@dataclass(frozen=True)
class Issue:
    block: int
    start: int       # Python str index in the block text
    end: int
    text: str
    kind: str
    message: str
    suggestions: tuple[str, ...]
    source: str      # "harper" or "spelling"


class GrammarFile(YamlFile):
    """<project>/grammar.yaml: words: [...], ignore: [{text, kind, message}]."""

    def __init__(self, project: Project) -> None:
        super().__init__(project.path / "grammar.yaml", project.path)
        if not isinstance(self.data, CommentedMap):
            self.data = CommentedMap()
        for key in ("words", "ignore"):
            if not isinstance(self.data.get(key), list):
                self.data[key] = CommentedSeq()

    def words(self) -> set[str]:
        return {str(w) for w in self.data["words"]}

    def ignored(self) -> set[tuple[str, str, str]]:
        return {
            (str(i.get("text")), str(i.get("kind")), str(i.get("message")))
            for i in self.data["ignore"] if isinstance(i, dict)
        }

    def addWord(self, word: str) -> None:
        if word and word not in self.words():
            self.data["words"].append(word)
            self.save()

    def ignore(self, text: str, kind: str, message: str) -> None:
        if (text, kind, message) in self.ignored():
            return
        entry = CommentedMap()
        entry["text"] = text
        entry["kind"] = kind
        entry["message"] = message
        entry.fa.set_flow_style()
        self.data["ignore"].append(entry)
        self.save()


class _Worker(QObject):

    done = pyqtSignal(str, list)

    def __init__(self) -> None:
        super().__init__()
        self._dialect: str | None = None
        self._checker = None

    @pyqtSlot(str, list)
    def run(self, dialect: str, texts: list) -> None:
        if dialect != self._dialect:
            from scriptorium_harper import Checker

            self._checker = Checker(dialect)
            self._dialect = dialect
        assert self._checker is not None
        self.done.emit(dialect, list(zip(texts, self._checker.check_many(texts))))


class GrammarService(QObject):
    """Draws cached Harper results; checks new paragraph texts in a thread."""

    _request = pyqtSignal(str, list)
    checked = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.dialect: str | None = None
        self.file: GrammarFile | None = None
        self.spellingByHunspell = True
        self.extraWords: set[str] = set()
        self._ignored: set[tuple[str, str, str]] = set()
        self._words: set[str] = set()
        self._cache: OrderedDict[str, list[Hit]] = OrderedDict()
        self._pending: dict[str, set[int]] = {}
        self._waiting: dict[str, set[int]] = {}
        self._busy = False
        self._hl: QSyntaxHighlighter | None = None
        self._sync: tuple[str, object] | None = None
        self.focusBlock: Callable[[], int] = lambda: 0  # paragraphs near this are checked first

        self._fmt = QTextCharFormat()
        self._fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
        self._fmt.setUnderlineColor(QColor(0x2A, 0x6F, 0xDB))

        self._thread = QThread(self)
        self._worker = _Worker()
        self._worker.moveToThread(self._thread)
        self._request.connect(self._worker.run)
        self._worker.done.connect(self._done)
        self._thread.start()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DELAY_MS)
        self._timer.timeout.connect(self._send)

    def stop(self) -> None:
        self._timer.stop()
        self._thread.quit()
        self._thread.wait(5000)

    # Project settings

    def setProject(self, project: Project | None) -> None:
        self.file = GrammarFile(project) if project else None
        language = project.language if project else None
        self.setDialect(language if language in HARPER_DIALECTS else None)
        self._reloadLists()

    def setDialect(self, dialect: str | None) -> None:
        if dialect != self.dialect:
            self.dialect = dialect
            self._cache.clear()
            self._pending.clear()
            self._waiting.clear()

    def _reloadLists(self) -> None:
        self._ignored = self.file.ignored() if self.file else set()
        self._words = self.file.words() if self.file else set()

    def words(self) -> set[str]:
        return set(self._words)

    def addWord(self, word: str) -> None:
        if self.file:
            self.file.addWord(word)
            self._reloadLists()

    def ignore(self, text: str, kind: str, message: str) -> None:
        if self.file:
            self.file.ignore(text, kind, message)
            self._reloadLists()

    # Highlighting

    def visible(self, text: str, hits: list[Hit]) -> list[Hit]:
        out = []
        for h in hits:
            s, e, kind, message, _ = h
            flagged = text[s:e]
            if (flagged, kind, message) in self._ignored:
                continue
            if kind == "Spelling" and (
                self.spellingByHunspell or flagged in self._words or flagged in self.extraWords
            ):
                continue
            out.append(h)
        return out

    def lintsFor(self, hl: QSyntaxHighlighter, text: str) -> list[Hit] | None:
        """Cached visible lints for text, or None (and queue it) if not checked yet."""
        if self.dialect is None or not text.strip():
            return []
        self._hl = hl
        hits = self._cache.get(text)
        if hits is None:
            block = hl.currentBlock().blockNumber()
            self._pending.setdefault(text, set()).add(block)
            if not self._busy:
                self._timer.start()
            return None
        self._cache.move_to_end(text)
        return self.visible(text, hits)

    def format(self) -> QTextCharFormat:
        return self._fmt

    def _send(self) -> None:
        if self._busy or not self._pending or self.dialect is None:
            return
        focus = self.focusBlock()
        texts = sorted(self._pending, key=lambda t: min(abs(b - focus) for b in self._pending[t]))[:BATCH]
        for t in texts:
            self._waiting[t] = self._pending.pop(t)
        self._busy = True
        self._request.emit(self.dialect, texts)

    @pyqtSlot(str, list)
    def _done(self, dialect: str, results: list) -> None:
        self._busy = False
        if dialect == self.dialect:
            for text, hits in results:
                self._cache[text] = [tuple(h) for h in hits]
            while len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
            self._redraw([(t, self._waiting.pop(t, set())) for t, _ in results])
        if self._pending:
            self._send()
        else:
            self.checked.emit()

    def _redraw(self, items: list[tuple[str, set[int]]]) -> None:
        hl = self._hl
        doc = hl.document() if hl else None
        if hl is None or doc is None:
            return
        for text, blocks in items:
            for n in blocks:
                block = doc.findBlockByNumber(n)
                if block.isValid() and block.text().endswith(text):
                    hl.rehighlightBlock(block)

    def isIdle(self) -> bool:
        return not self._busy and not self._pending

    # Explicit checks

    def checkNow(self, texts: list[str]) -> list[list[Hit]]:
        """Synchronous check (for Check scene). Uses the cache where possible."""
        if self.dialect is None:
            return [[] for _ in texts]
        missing = [t for t in texts if t not in self._cache]
        if missing:
            if self._sync is None or self._sync[0] != self.dialect:
                from scriptorium_harper import Checker

                self._sync = (self.dialect, Checker(self.dialect))
            for t, hits in zip(missing, self._sync[1].check_many(missing)):
                self._cache[t] = [tuple(h) for h in hits]
        return [self.visible(t, self._cache[t]) for t in texts]


def wordAt(text: str, pos: int) -> tuple[int, int, str] | None:
    for m in _WORD.finditer(text):
        if m.start() <= pos <= m.end():
            return m.start(), m.end(), m.group()
    return None


def words(text: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in _WORD.finditer(text)]
