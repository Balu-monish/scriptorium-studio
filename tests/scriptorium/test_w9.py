"""Scriptorium W9: packaging support, new project, book goals, hook check (QW9.1-QW9.4)."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
import time

from pathlib import Path

import pytest

from novelwriter.guimain import GuiMain

from scriptorium import APP_NAME, __version__, history
from scriptorium.newproject import FOLDERS, BookGoalDialog, createProject, setBookGoal
from scriptorium.project import Project, Settings, appDir
from scriptorium.studiobar import NewBookDialog
from scriptorium.yamlio import StudioError

pytestmark = pytest.mark.gui

ROOT = Path(__file__).resolve().parents[2]


def testW9_SettingsNextToExeWhenPackaged(monkeypatch, tmp_path: Path):
    assert appDir() == ROOT
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ScriptoriumStudio.exe"))
    assert appDir() == tmp_path


def testW9_CreateProject(tmp_path: Path):
    path = createProject(tmp_path, "The Ember Cycle", "en-US", 250000)
    assert path == tmp_path / "The Ember Cycle"
    for folder in FOLDERS:
        assert (path / folder).is_dir(), folder
    p = Project(path)
    assert p.title == "The Ember Cycle" and p.language == "en-US"
    assert p.meta.data["goal-words"] == 250000
    assert p.books == []
    assert history.pending(path) == []  # first commit made
    assert history.fileHistory(path, "project.yaml")[0].message == "New project The Ember Cycle"
    with pytest.raises(StudioError, match="already exists"):
        createProject(tmp_path, "The Ember Cycle")
    with pytest.raises(StudioError, match="cannot contain"):
        createProject(tmp_path, "Part: One")
    with pytest.raises(StudioError, match="title is needed"):
        createProject(tmp_path, "  ")
    with pytest.raises(StudioError, match="does not exist"):
        createProject(tmp_path / "nowhere", "X")


def testW9_BookGoal(tmp_path: Path):
    path = createProject(tmp_path, "Series")
    p = Project(path)
    p.addBook("B1", "Ember")
    setBookGoal(p, "B1", 90000, dt.date(2027, 9, 30))
    again = Project(path)
    assert again.book("B1")["goal-words"] == 90000
    assert again.book("B1")["deadline"] == dt.date(2027, 9, 30)
    assert "deadline: 2027-09-30" in (path / "books.yaml").read_text(encoding="utf-8")
    setBookGoal(again, "B1", None, None)
    assert "goal-words" not in Project(path).book("B1")
    with pytest.raises(StudioError):
        setBookGoal(again, "B1", 0, None)
    with pytest.raises(StudioError):
        setBookGoal(again, "B9", 100, None)


def testW9_NewProjectAndFirstBook(qtbot, nwGUI: GuiMain, tmp_path: Path, studioSettings: Path):
    """QW9.3: new project + first book with goal and language (the 2-minute limit is timed by hand)."""
    start = time.monotonic()
    tools = nwGUI.studioTools
    root = tmp_path / "Projects"
    root.mkdir()
    assert tools.chooseProjectsRoot(root) == root
    assert Settings(studioSettings).projectsRoot == root.resolve()

    path = createProject(root, "Ash Road", "en-GB", 180000)
    tools.openProject(path)
    bar = nwGUI.studioBar
    assert bar.projectBox.currentText() == "Ash Road"

    dlg = NewBookDialog(nwGUI.studio.session.project, None, bar)
    dlg.title.setText("Kindling")
    dlg._ok()
    assert dlg.result() == dlg.DialogCode.Accepted
    project = nwGUI.studio.session.project
    bookId = str(project.books[0]["id"])

    goal = BookGoalDialog(project, bookId, bar)
    goal.goal.setValue(90000)
    goal.hasDeadline.setChecked(True)
    goal._ok()
    assert goal.result() == goal.DialogCode.Accepted

    dash = nwGUI.dashboard
    dash.show()
    row = dash.books.topLevelItem(0)
    assert row.text(0) == f"{bookId} – Kindling" and row.text(3) == "90,000"
    assert dash.totals.text().startswith("<b>Ash Road</b>: ")
    assert Project(path).language == "en-GB"
    assert time.monotonic() - start < 120
    dash.close()


def testW9_VersionShown(nwGUI: GuiMain):
    """W9.1: the version is shown in the app."""
    assert nwGUI.studioTools.versionLabel.text().strip() == f"{APP_NAME} {__version__}"
    assert APP_NAME == "Scriptorium Studio"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def testW9_HookCheck(tmp_path: Path, monkeypatch, capsys):
    """W9.3: unmarked changes to novelwriter/ and more than 5 hooks fail the check."""
    sys.path.insert(0, str(ROOT / "setup" / "studio"))
    try:
        import hookcheck
    finally:
        sys.path.pop(0)
    repo = tmp_path / "repo"
    (repo / "novelwriter").mkdir(parents=True)
    (repo / "novelwriter" / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (repo / "HOOKS.md").write_text("| 1 | `novelwriter/a.py` | x |\n", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "base", "--allow-empty")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    _git(repo, "tag", "base")

    (repo / "novelwriter" / "a.py").write_text("x = 1\nhook()  # SCRIPTORIUM HOOK 1\ny = 2\n", encoding="utf-8")
    assert hookcheck.main(["--repo", str(repo), "--base", "base", "--no-tests"]) == 0

    (repo / "novelwriter" / "a.py").write_text("x = 1\nhook()  # SCRIPTORIUM HOOK 1\nz = 3\n", encoding="utf-8")
    assert hookcheck.main(["--repo", str(repo), "--base", "base", "--no-tests"]) == 1
    out = capsys.readouterr().out
    assert "added line without marker: z = 3" in out and "upstream line removed: y = 2" in out

    lines = "".join(f"h()  # SCRIPTORIUM HOOK {n}\n" for n in range(1, 7))
    (repo / "novelwriter" / "a.py").write_text("x = 1\n" + lines + "y = 2\n", encoding="utf-8")
    _git(repo, "add", ".")
    assert hookcheck.main(["--repo", str(repo), "--base", "base", "--no-tests"]) == 1
    out = capsys.readouterr().out
    assert "more than 5 hook points" in out and "not in HOOKS.md: [2, 3, 4, 5, 6]" in out


def testW9_SpecBundlesWhatStudioNeeds():
    """W9.1: the PyInstaller spec ships novelWriter's assets, Studio's assets, templates and the Azgaar copy."""
    spec = (ROOT / "setup" / "studio" / "ScriptoriumStudio.spec").read_text(encoding="utf-8")
    for needed in ('"assets")', '"scriptorium/assets")', '"templates")', '"vendor/azgaar")',
                   'collect_data_files("enchant")',
                   'NAME = "ScriptoriumStudio"'):
        assert needed in spec, needed
