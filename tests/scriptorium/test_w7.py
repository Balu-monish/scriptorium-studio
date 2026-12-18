"""Scriptorium W7: history (dulwich), restore, backup button, export (QW7.1-QW7.3)."""

from __future__ import annotations

import hashlib
import re
import sys
import zipfile

from pathlib import Path

import pytest

from novelwriter.guimain import GuiMain

from scriptorium import history
from scriptorium.project import Settings
from scriptorium.tools import BackupRunner
from scriptorium.yamlio import StudioError
from tests.scriptorium.test_w2 import KAEL, _write
from tests.scriptorium.test_w4 import _openBook, _project

pytestmark = pytest.mark.gui


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# History, no window


def testW7_CommitAllCreatesRepoAndIgnores(tmp_path: Path):
    p = _project(tmp_path)
    _write(p / "Books/B1 - Ember/meta/index.json", "{}")
    _write(p / "Exports/B1.docx", "x")
    first = history.commitAll(p, "First")
    assert first and len(first) == 40
    assert (p / ".git").is_dir()
    assert (p / ".gitignore").read_text(encoding="utf-8") == history.GITIGNORE
    assert history.pending(p) == []
    assert history.fileAt(p, first, "Books/B1 - Ember/meta/index.json") is None  # ignored
    assert history.fileAt(p, first, "Exports/B1.docx") is None
    assert history.commitAll(p, "Nothing new") is None


def testW7_DeletionsAndNewFilesCommitted(tmp_path: Path):
    p = _project(tmp_path)
    history.commitAll(p, "First")
    (p / "Lore/characters/Kael.md").unlink()
    _write(p / "Lore/characters/Tavin.md", "---\ntype: character\nname: Tavin\n---\n")
    assert set(history.pending(p)) == {"Lore/characters/Kael.md", "Lore/characters/Tavin.md"}
    sha = history.commitAll(p, "Second")
    assert sha and history.pending(p) == []
    assert history.fileAt(p, sha, "Lore/characters/Kael.md") is None
    assert history.fileAt(p, sha, "Lore/characters/Tavin.md") is not None


def testW7_FileHistoryDiffRestore(tmp_path: Path):
    """QW7.1 without the window: edit, commit, restore the old version."""
    p = _project(tmp_path)
    rel = "Lore/characters/Kael.md"
    _write(p / rel, KAEL, "\r\n")
    v1 = history.commitAll(p, "Kael v1")
    _write(p / rel, KAEL.replace("Brother.", "Brother. Blacksmith."), "\r\n")
    v2 = history.commitAll(p, "Kael v2")
    versions = history.fileHistory(p, rel)
    assert [v.sha for v in versions] == [v2, v1]
    assert versions[0].message == "Kael v2"
    d = history.diff(history.fileAt(p, v1, rel), (p / rel).read_bytes())
    assert "-Brother.\n" in d and "+Brother. Blacksmith.\n" in d

    _write(p / rel, KAEL.replace("Brother.", "Brother. Unsaved idea."), "\r\n")
    history.restore(p, v1, rel)
    raw = (p / rel).read_bytes()
    assert raw == KAEL.replace("\n", "\r\n").encode()  # old text, the file's own line endings
    before = history.fileHistory(p, rel)[0]
    assert before.message == f"Before restoring {rel}"
    assert b"Unsaved idea." in history.fileAt(p, before.sha, rel)
    with pytest.raises(StudioError):
        history.restore(p, v1, "Lore/characters/Nobody.md")
    assert history.fileHistory(tmp_path / "nowhere", rel) == []


# Backup runner (W7.3)


def _backupSettings(studioSettings: Path, cmd: list[str]) -> None:
    s = Settings(studioSettings)
    s.data["backup-command"] = cmd
    s.save()


def testW7_BackupRestoreHashesMatch(qtbot, tmp_path: Path, studioSettings: Path):
    """QW7.2 with a stand-in backup job (restic is set up in E5): back up, restore one file, hashes match."""
    p = _project(tmp_path / "Projects")
    store = tmp_path / "backup-store"
    script = (
        "import shutil, sys; shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True); print('copied')"
    )
    _backupSettings(studioSettings, [sys.executable, "-c", script, str(p), str(store)])
    runner = BackupRunner()
    with qtbot.waitSignal(runner.done, timeout=20000) as sig:
        assert runner.run()
    assert sig.args[0].startswith("Last backup") and sig.args[0].endswith("OK")
    last = Settings(studioSettings).data["backup-last"]
    assert last["ok"] is True and last["exit"] == 0 and last["output"] == "copied"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    rel = Path("Lore/characters/Mira.md")
    restored = scratch / rel.name
    restored.write_bytes((store / rel).read_bytes())
    assert _sha(restored) == _sha(p / rel)


def testW7_BackupFailureShown(qtbot, studioSettings: Path):
    runner = BackupRunner()
    msgs: list[str] = []
    runner.done.connect(msgs.append)
    assert not runner.run()
    assert msgs[-1].startswith("No backup job set")
    _backupSettings(studioSettings, [sys.executable, "-c", "import sys; print('disk full'); sys.exit(3)"])
    with qtbot.waitSignal(runner.done, timeout=20000):
        runner.run()
    assert msgs[-1].endswith("FAILED (exit 3)")
    assert Settings(studioSettings).data["backup-last"]["output"] == "disk full"
    _backupSettings(studioSettings, [str(Path(sys.executable).with_name("no-such-backup.exe"))])
    with qtbot.waitSignal(runner.done, timeout=20000):
        runner.run()
    assert "FAILED" in msgs[-1]


# In the real window


@pytest.fixture
def studio(tmp_path: Path, studioSettings: Path) -> Path:
    root = tmp_path / "Projects"
    proj = _project(root)
    Settings(studioSettings).projectsRoot = root
    return proj


def _scene(nwGUI: GuiMain, text: str) -> str:
    from novelwriter import SHARED

    editor = nwGUI.docEditor
    item = next(it for it in SHARED.project.tree if it.isFileType() and it.itemName.startswith("Scene"))
    assert nwGUI.docPanes.openDocument(item.itemHandle)
    editor.setPlainText(text)
    nwGUI.docPanes.saveDocument()
    return item.itemHandle


def testW7_SceneEditCommitRestore(qtbot, nwGUI: GuiMain, studio: Path):
    """QW7.1: edit a scene, commit, edit again, restore the old version in the open editor."""
    _openBook(nwGUI, studio, "B1")
    tools = nwGUI.studioTools
    handle = _scene(nwGUI, "### Scene 1.1\n\nThe first draft.\n")
    assert tools.commitNow()
    _scene(nwGUI, "### Scene 1.1\n\nA worse second draft.\n")
    dlg = tools.openHistory()
    assert dlg.target.currentText().startswith("Scene: ")
    assert dlg.target.currentData()[2] == handle
    assert dlg.versions.count() >= 1
    assert "+A worse second draft." in dlg.diffView.toPlainText()
    assert dlg.restoreSelected(confirm=False)
    assert "The first draft." in nwGUI.docEditor.getText()
    nwGUI.docEditor.undo()  # the restore is one undo step
    assert "A worse second draft." in nwGUI.docEditor.getText()
    nwGUI.docEditor.redo()
    content = next((studio / "Books/B1 - Ember/content").glob(f"{handle}.*"))
    assert "The first draft." in content.read_text(encoding="utf-8")
    dlg.close()


def testW7_LoreRestore(qtbot, nwGUI: GuiMain, studio: Path):
    _openBook(nwGUI, studio, "B1")
    tools = nwGUI.studioTools
    panel = nwGUI.lorePanel
    key = "Lore/characters/Kael.md"
    assert tools.commitNow()
    panel.openFull(key)
    qtbot.keyClicks(panel.form.fields["role"], "smith")
    panel.form.flush()
    dlg = tools.openHistory()
    i = dlg.target.findText("Lore: Kael")
    assert i >= 0
    dlg.target.setCurrentIndex(i)
    assert "+role: smith" in dlg.diffView.toPlainText()
    assert dlg.restoreSelected(confirm=False)
    assert (studio / key).read_text(encoding="utf-8") == KAEL
    assert panel.form.fields["role"].text() == ""
    dlg.close()


def testW7_AutoCommitAtSessionEnd(qtbot, nwGUI: GuiMain, studio: Path, tmp_path: Path):
    tools = nwGUI.studioTools
    nwGUI.studioBar.selectProject(studio)
    assert tools.sessionEnd()  # first commit of the project
    _write(studio / "Lore/characters/Tavin.md", "---\ntype: character\nname: Tavin\n---\n")
    other = _project(tmp_path / "Projects", "Other")
    nwGUI.studioBar.refresh()
    nwGUI.studioBar.selectProject(other)
    qtbot.waitUntil(lambda: history.pending(studio) == [], timeout=5000)  # committed when switching away
    assert history.fileHistory(studio, "Lore/characters/Tavin.md")[0].message.startswith("Session end")


def testW7_ExportDocxChaptersInOrder(qtbot, nwGUI: GuiMain, studio: Path):
    """QW7.3: DOCX export into Exports\\; chapters in order (opening it in LibreOffice is a manual check)."""
    _openBook(nwGUI, studio, "B1")
    bar = nwGUI.studioBar
    assert bar.addChapter()
    assert bar.addChapter()
    out = nwGUI.studioTools.export("DOCX")
    assert out == studio / "Exports" / "B1 - Ember.docx"
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        xml = z.read("word/document.xml").decode("utf-8")
    text = " ".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))
    chapters = re.findall(r"Chapter (\d+)", text)
    assert chapters[:3] == ["1", "2", "3"]
    pdf = nwGUI.studioTools.export("PDF")
    assert pdf is not None and pdf.read_bytes().startswith(b"%PDF")
    assert history.GITIGNORE.splitlines()[1] == "Exports/"


# Developer verification 18 Dec


def testW7_DV_LoreRestoreRefusedWhileUnsaved(qtbot, nwGUI: GuiMain, studio: Path):
    """Keep mine would otherwise overwrite the restored text with the pending edit."""
    from scriptorium.session import UNSAVED

    _openBook(nwGUI, studio, "B1")
    tools, panel = nwGUI.studioTools, nwGUI.lorePanel
    key = "Lore/characters/Kael.md"
    assert tools.commitNow()
    panel.openFull(key)
    qtbot.keyClicks(panel.form.fields["role"], "smith")
    _write(studio / key, KAEL.replace("Brother.", "Brother. Outside."))
    assert not panel.session.flush()
    before = (studio / key).read_bytes()
    dlg = tools.openHistory()
    dlg.target.setCurrentIndex(dlg.target.findText("Lore: Kael"))
    assert not dlg.restoreSelected(confirm=False)
    assert dlg.status.text() == UNSAVED
    assert (studio / key).read_bytes() == before
    panel.form._reloadFromDisk()
    assert dlg.restoreSelected(confirm=False)
    dlg.close()


def testW7_DV_GitLockIsAClearError(qtbot, nwGUI: GuiMain, studio: Path):
    _openBook(nwGUI, studio, "B1")
    tools = nwGUI.studioTools
    _scene(nwGUI, "### Scene 1.1\n\nFirst.\n")
    assert tools.commitNow()
    _scene(nwGUI, "### Scene 1.1\n\nSecond.\n")
    (studio / ".git/index.lock").write_text("")
    with pytest.raises(StudioError, match="in use by another git program"):
        history.commitAll(studio, "x")
    dlg = tools.openHistory()
    assert not dlg.restoreSelected(confirm=False)
    assert "in use by another git program" in dlg.status.text()
    assert "Second." in nwGUI.docEditor.getText()
    (studio / ".git/index.lock").unlink()
    assert dlg.restoreSelected(confirm=False)
    dlg.close()
