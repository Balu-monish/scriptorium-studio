"""Form editor for one lore page, built from the schema. Saves as you type."""

from __future__ import annotations

import shutil

from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)
from ruamel.yaml.comments import CommentedSeq

from scriptorium.lore import LorePage
from scriptorium.books import documentTitles
from scriptorium.schema import CARD_FIELDS, TYPES
from scriptorium.session import LoreSession, joinBody, splitBody
from scriptorium.yamlio import StudioError, WriteError

SAVE_DELAY_MS = 400
LONG_FIELDS = frozenset({
    "motivation", "secret", "voice", "tone-with-others", "arc-start", "arc-end",
    "economy", "culture-religion", "dangers", "senses", "scenes", "goal", "resources",
    "public-face", "hidden-truth", "rules", "costs-limits", "who-can-use",
    "story-consequences", "what", "consequences",
})
SKIP = frozenset({"type", "name", "aliases", "relationships", "portrait"})
PORTRAIT_SIZE = 120


def kritaExe() -> str | None:
    found = shutil.which("krita")
    if found:
        return found
    for p in (r"C:\Program Files\Krita (x64)\bin\krita.exe", r"C:\Program Files\Krita\bin\krita.exe"):
        if Path(p).is_file():
            return p
    return None


def formLayout(parent: QWidget | None = None) -> QFormLayout:
    """Labels above fields, so the form fits a narrow dock."""
    f = QFormLayout(parent) if parent else QFormLayout()
    f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
    f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return f


def label(field: str) -> str:
    return field.replace("-", " ").capitalize()


def portraitPixmap(path: Path | None, size: int) -> QPixmap:
    if path and path.is_file():
        pix = QPixmap(str(path))
        if not pix.isNull():
            return pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    return QPixmap()


class LoreForm(QScrollArea):

    opened = pyqtSignal()
    closed = pyqtSignal()
    status = pyqtSignal(str)
    moreRequested = pyqtSignal(str)
    jumpRequested = pyqtSignal(str, str, str)  # book id, document handle, name
    mapRequested = pyqtSignal(str)  # a place's map: file in World\ (W8.3)

    def __init__(self, session: LoreSession, parent: QWidget | None = None, compact: bool = False) -> None:
        super().__init__(parent)
        self.session = session
        self.compact = compact
        self.key: str | None = None
        self.page: LorePage | None = None
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SAVE_DELAY_MS)
        self._timer.timeout.connect(self.flush)
        self._conflict = False
        self.fields: dict[str, QWidget] = {}
        session.addFlusher(self.flush)
        session.indexChanged.connect(self._rebind)

    # Page handling

    def openPage(self, key: str) -> bool:
        """Show a page. Refused (False) while this form's edit is still unsaved."""
        if not self.flush():
            return key == self.key  # keep the user's unsaved version on screen
        assert self.session.index is not None
        self.key = key
        self.page = self.session.index.pages[key]
        self._conflict = False
        self._build()
        self.opened.emit()
        return True

    def closePage(self) -> None:
        if not self.flush():
            return
        self.key = self.page = None
        self.closed.emit()

    def flush(self, force: bool = False) -> bool:
        """Save pending edits. False if they are still unsaved."""
        self._timer.stop()
        if self.page is None or not self.page.dirty:
            return True
        try:
            self.page.save(force=force)
            self._conflict = False
            self.status.emit("Saved")
            return True
        except WriteError as e:
            self.status.emit(f"Not saved yet, retrying: {e}")
            self._timer.start()
        except StudioError as e:
            self._conflict = True
            self.status.emit(f"Not saved: {e}")
            self._conflictBox.show()
        return False

    @property
    def unsaved(self) -> bool:
        return self.page is not None and self.page.dirty

    def _changed(self) -> None:
        self._timer.start()

    def _rebind(self) -> None:
        """After an index rebuild, point at the fresh page object."""
        if self.key is None or self.session.index is None:
            return
        fresh = self.session.index.pages.get(self.key)
        if fresh is None:
            self.key = self.page = None
            self.closed.emit()
            return
        if self.page is fresh:
            return
        old = self.page
        if old is not None and old.dirty:
            return  # unsaved after a failed save: keep the user's version
        self.page = fresh
        if old is None or old.text() != fresh.text():
            self._build()

    # Form

    def _build(self) -> None:
        page = self.page
        assert page is not None and self.session.index is not None
        lt = TYPES[page.type]
        self.fields = {}
        root = QWidget(self)
        box = QVBoxLayout(root)

        top = QHBoxLayout()
        back = QPushButton("‹ Lore")
        back.clicked.connect(self.closePage)
        top.addWidget(back)
        if self.compact:
            more = QPushButton("More…")
            more.clicked.connect(lambda: self.key and self.moreRequested.emit(self.key))
            top.addWidget(more)
            self.fields["more"] = more
        top.addStretch(1)
        top.addWidget(QLabel(lt.name.capitalize()))
        box.addLayout(top)

        self._conflictBox = QWidget()
        cb = QHBoxLayout(self._conflictBox)
        cb.setContentsMargins(0, 0, 0, 0)
        cb.addWidget(QLabel("Changed outside Studio."))
        keep = QPushButton("Keep mine")
        keep.clicked.connect(lambda: self.flush(force=True) and self._conflictBox.hide())
        load = QPushButton("Load file")
        load.clicked.connect(self._reloadFromDisk)
        cb.addWidget(keep)
        cb.addWidget(load)
        self._conflictBox.setVisible(self._conflict)
        box.addWidget(self._conflictBox)

        head = QHBoxLayout()
        if lt.name == "character" or "portrait" in page.data:
            head.addWidget(self._portraitBox())
        form = formLayout()
        name = QLineEdit(page.name)
        name.editingFinished.connect(lambda: self._rename(name))
        form.addRow("Name", name)
        self.fields["name"] = name
        if not self.compact:
            aliases = QLineEdit(", ".join(page.aliases))
            aliases.setPlaceholderText("Other names, comma separated")
            aliases.textEdited.connect(lambda t: self._setAliases(t))
            form.addRow("Aliases", aliases)
            self.fields["aliases"] = aliases
        elif page.aliases:
            aliasesLabel = QLabel("Also: " + ", ".join(page.aliases))
            aliasesLabel.setWordWrap(True)
            aliasesLabel.setTextFormat(Qt.TextFormat.PlainText)
            form.addRow(aliasesLabel)
        head.addLayout(form, 1)
        box.addLayout(head)

        form = formLayout()
        shown = CARD_FIELDS.get(lt.name, ()) if self.compact else lt.fields
        for field in shown:
            if field in SKIP:
                continue
            w = self._fieldWidget(field, lt.links.get(field), field in lt.lists)
            if field == "map" and isinstance(w, QLineEdit):
                w = self._withMapButton(w)
            form.addRow(label(field), w)
        box.addLayout(form)

        if lt.name == "character" or "relationships" in page.data:
            box.addWidget(self._relationsBox())
        box.addWidget(self._appearancesBox())
        if self.compact:
            box.addStretch(1)
            self.setWidget(root)
            return

        extra = [f for f in page.data if f not in lt.fields]
        if extra:
            grp = QGroupBox("Other fields")
            ef = formLayout(grp)
            for field in extra:
                ef.addRow(label(field), self._fieldWidget(str(field), None, False))
            box.addWidget(grp)

        box.addWidget(self._bodyBox())
        box.addStretch(1)
        self.setWidget(root)

    def _fieldWidget(self, field: str, linkType: str | None, isList: bool) -> QWidget:
        page = self.page
        assert page is not None and self.session.index is not None
        value = page.get(field)
        if linkType and isList:
            w = QListWidget()
            w.setMaximumHeight(110)
            chosen = {str(v) for v in (value or [])}
            names = sorted(self._namesOf(linkType) | chosen)
            for n in names:
                it = QListWidgetItem(n)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if n in chosen else Qt.CheckState.Unchecked)
                w.addItem(it)
            w.itemChanged.connect(lambda _: self._setChecked(field, w))
        elif linkType:
            w = QComboBox()
            w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(8)
            current = "" if value is None else str(value)
            names = sorted(self._namesOf(linkType) - {page.name})
            w.addItem("")
            w.addItems(names)
            if current and current not in names:
                w.addItem(current)
                w.setItemData(w.count() - 1, QColor("red"), Qt.ItemDataRole.ForegroundRole)
            w.setCurrentText(current)
            w.currentTextChanged.connect(lambda t: self._set(field, t))
        elif isinstance(value, (dict, list)):
            w = QLabel("(kept as written in the file)")
            w.setEnabled(False)
        elif field in LONG_FIELDS:
            w = QPlainTextEdit("" if value is None else str(value))
            w.setTabChangesFocus(True)
            w.setFixedHeight(44 if self.compact else 60)
            w.textChanged.connect(lambda: self._set(field, w.toPlainText()))
        else:
            w = QLineEdit("" if value is None else str(value))
            w.textEdited.connect(lambda t: self._set(field, t))
        self.fields[field] = w
        return w

    def _withMapButton(self, edit: QLineEdit) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        edit.setPlaceholderText("File in World\\, e.g. Ember.map")
        btn = QPushButton("Open map")
        btn.clicked.connect(lambda: edit.text().strip() and self.mapRequested.emit(edit.text().strip()))
        lay.addWidget(edit, 1)
        lay.addWidget(btn)
        self.fields["map.open"] = btn
        return row

    def _namesOf(self, type_: str) -> set[str]:
        assert self.session.index is not None
        return {p.name for p in self.session.index.pages.values() if p.type == type_}

    def _set(self, field: str, text: str) -> None:
        assert self.page is not None
        old = self.page.get(field)
        if text == ("" if old is None else str(old)):
            return
        self.page.set(field, text if text != "" else None)
        self._changed()

    def _setAliases(self, text: str) -> None:
        assert self.page is not None
        names = [a.strip() for a in text.split(",") if a.strip()]
        self._setList("aliases", names)

    def _setChecked(self, field: str, w: QListWidget) -> None:
        assert self.page is not None
        names = [w.item(i).text() for i in range(w.count())
                 if w.item(i).checkState() == Qt.CheckState.Checked]
        self._setList(field, names)

    def _setList(self, field: str, names: list[str]) -> None:
        """Set a list field in place; inline [a, b] unless it was a block list."""
        assert self.page is not None
        seq = self.page.get(field)
        if not isinstance(seq, CommentedSeq):
            seq = CommentedSeq()
            self.page.set(field, seq)
        elif [str(a) for a in seq] == names:
            return
        if seq.fa.flow_style() is not False:
            seq.fa.set_flow_style()
        seq.clear()
        seq.extend(names)
        self.page.touch()
        self._changed()

    def _rename(self, w: QLineEdit) -> None:
        assert self.page is not None and self.key is not None
        new = w.text().strip()
        if not new or new == self.page.name:
            w.setText(self.page.name)
            return
        key, self.key = self.key, None  # keep _rebind from closing the form
        try:
            self.key = self.session.rename(key, new)
            self.status.emit(f"Renamed to {new}")
        except StudioError as e:
            self.key = key
            w.setText(self.page.name)
            self.status.emit(str(e))
        self._reopen()

    def _reloadFromDisk(self) -> None:
        self._conflict = False
        self.page = None
        self.session.rebuild()
        if self.key and self.session.index and self.key in self.session.index.pages:
            self.openPage(self.key)

    # Relationships

    def _relationsBox(self) -> QGroupBox:
        assert self.page is not None and self.key is not None and self.session.index is not None
        ix = self.session.index
        grp = QGroupBox("Relationships")
        lay = QVBoxLayout(grp)
        for r in ix.relations.get(self.key, []):
            row = QHBoxLayout()
            other = ix.pages[r.other]
            txt = f"{other.name} — {r.kind}" + ("" if r.stated else " (from their page)")
            row.addWidget(QLabel(txt), 1)
            lay.addLayout(row)
            if self.compact:
                continue
            rm = QPushButton("Remove")
            rm.clicked.connect(lambda _=False, o=r.other: self._removeRel(o))
            row.addWidget(rm)
        if self.compact:
            return grp
        add = QHBoxLayout()
        who = QComboBox()
        who.addItems(sorted(self._namesOf("character") - {self.page.name}))
        who.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        who.setMinimumContentsLength(6)
        kind = QLineEdit()
        kind.setPlaceholderText("e.g. sister")
        btn = QPushButton("Add")
        btn.clicked.connect(lambda: self._addRel(who.currentText(), kind.text()))
        add.addWidget(who, 1)
        add.addWidget(kind, 1)
        add.addWidget(btn)
        lay.addLayout(add)
        self.fields["relationships.who"] = who
        self.fields["relationships.kind"] = kind
        self.fields["relationships.add"] = btn
        return grp

    def _addRel(self, name: str, kind: str) -> None:
        if not name or not kind.strip() or self.key is None or self.session.index is None:
            self.status.emit("Choose a character and a kind")
            return
        other = self.session.index.byName.get(name)
        if other is None:
            return
        try:
            self.session.addRelationship(self.key, other, kind.strip())
        except StudioError as e:
            self.status.emit(str(e))
        self._reopen()

    def _removeRel(self, other: str) -> None:
        if self.key is None:
            return
        try:
            self.session.removeRelationship(self.key, other)
        except StudioError as e:
            self.status.emit(str(e))
        self._reopen()

    def _reopen(self) -> None:
        if self.key and self.session.index and self.key in self.session.index.pages:
            self.page = self.session.index.pages[self.key]
            self._build()

    # Appearances

    def _appearancesBox(self) -> QGroupBox:
        assert self.page is not None and self.key is not None and self.session.index is not None
        project = self.session.project
        assert project is not None
        grp = QGroupBox("Appearances")
        lay = QVBoxLayout(grp)
        found = self.session.index.appearances.get(self.key, {})
        if not found:
            lay.addWidget(QLabel("Not in any book yet"))
        for depth, b in project.tree():
            bookId = str(b["id"])
            handles = found.get(bookId)
            if not handles:
                continue
            folder = project.bookFolder(bookId)
            titles = documentTitles(folder) if folder else {}
            row = QHBoxLayout()
            n = len(handles)
            row.addWidget(QLabel(f"{bookId} – {b['title']}: {n} document{'s' if n != 1 else ''}"), 1)
            first = QPushButton(f"First: {titles.get(handles[0]) or handles[0]}")
            first.setToolTip("Open where it first appears")
            first.clicked.connect(
                lambda _=False, bk=bookId, h=handles[0]: self.jumpRequested.emit(bk, h, self._jumpName(bk, h))
            )
            row.addWidget(first)
            self.fields[f"appear.{bookId}"] = first
            lay.addLayout(row)
        return grp

    def _jumpName(self, bookId: str, handle: str) -> str:
        """The name or alias of this page used in that document."""
        assert self.page is not None and self.session.index is not None
        folder = self.session.project.bookFolder(bookId) if self.session.project else None
        names = [self.page.name, *self.page.aliases]
        text = ""
        for ext in (".md", ".nwd"):
            try:
                text = (folder / "content" / f"{handle}{ext}").read_text(encoding="utf-8") if folder else ""
                break
            except OSError:
                continue
        for _, _, n in self.session.index.matcher.find(text):
            if n in names:
                return n
        return self.page.name

    # Portrait

    def _portraitBox(self) -> QWidget:
        assert self.page is not None
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        size = PORTRAIT_SIZE // 2 if self.compact else PORTRAIT_SIZE
        pic = QLabel()
        pic.setFixedSize(size, size)
        pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pic.setStyleSheet("border: 1px solid palette(mid);")
        pix = portraitPixmap(self.session.assetPath(self.page.get("portrait")), size)
        if pix.isNull():
            pic.hide()
        else:
            pic.setPixmap(pix)
        self.fields["portrait"] = pic
        if self.compact:
            if pix.isNull():
                w.hide()
            lay.addWidget(pic)
            lay.addStretch(1)
            return w
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choosePortrait)
        krita = QPushButton("Open in Krita")
        exe = kritaExe()
        krita.setEnabled(exe is not None)
        krita.setToolTip("" if exe else "Krita is not installed")
        krita.clicked.connect(self._openKrita)
        lay.addWidget(pic)
        lay.addWidget(choose)
        lay.addWidget(krita)
        return w

    def _choosePortrait(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose portrait", "", "Images (*.png *.jpg *.jpeg *.webp *.kra)"
        )
        if path:
            self.setPortrait(Path(path))

    def setPortrait(self, source: Path) -> None:
        assert self.page is not None and self.key is not None
        self.page.set("portrait", self.session.importPortrait(self.key, source))
        self.flush()
        self._build()

    def _openKrita(self) -> None:
        assert self.page is not None and self.key is not None
        exe = kritaExe()
        if exe is None:
            return
        path = self.session.assetPath(self.page.get("portrait"))
        if path is None or not path.exists():
            assert self.session.index is not None
            blank = self.session.index.root / "Lore" / "assets" / "_blank.png"
            blank.parent.mkdir(parents=True, exist_ok=True)
            img = QImage(512, 512, QImage.Format.Format_ARGB32)
            img.fill(QColor("white"))
            img.save(str(blank))
            self.page.set("portrait", self.session.importPortrait(self.key, blank))
            blank.unlink()
            self.flush()
            path = self.session.assetPath(self.page.get("portrait"))
            self._build()
        QProcess.startDetached(exe, [str(path)])

    # Notes and changes by book

    def _bodyBox(self) -> QWidget:
        assert self.page is not None and self.session.project is not None
        notes, changes, rest = splitBody(self.page.body)
        notes = notes.rstrip("\n")
        entries = [[b, t] for b, t in changes]
        self._bodyParts = [notes, entries, rest]
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("Notes"))
        ed = QPlainTextEdit(notes)
        ed.setPlaceholderText("Free notes…")
        ed.setTabChangesFocus(True)
        ed.setMinimumHeight(120)
        ed.textChanged.connect(lambda: self._setBody(0, ed.toPlainText()))
        lay.addWidget(ed)
        self.fields["notes"] = ed
        grp = QGroupBox("Changes by book")
        form = formLayout(grp)
        books = [str(b["id"]) for b in self.session.project.books]
        for bid in books + list(dict.fromkeys(b for b, _ in changes if b not in books)):
            rows = [i for i, (b, _) in enumerate(entries) if b == bid]
            if not rows:
                entries.append([bid, ""])
                rows = [len(entries) - 1]
            book = self.session.project.book(bid)
            for n, i in enumerate(rows, 1):
                ln = QLineEdit(entries[i][1])
                ln.textEdited.connect(lambda t, i=i: self._setChange(i, t))
                name = f"{bid}" + (f" – {book['title']}" if book else "")
                form.addRow(name if n == 1 else f"{name} ({n})", ln)
                self.fields[f"changes.{bid}" if n == 1 else f"changes.{bid}.{n}"] = ln
        lay.addWidget(grp)
        return w

    def _setBody(self, part: int, text: str) -> None:
        assert self.page is not None
        if self._bodyParts[part] == text:
            return
        self._bodyParts[part] = text
        self._writeBody()

    def _setChange(self, row: int, text: str) -> None:
        self._bodyParts[1][row][1] = text
        self._writeBody()

    def _writeBody(self) -> None:
        assert self.page is not None
        notes, entries, rest = self._bodyParts
        self.page.body = joinBody(notes, [(b, t) for b, t in entries], rest)
        self._changed()
