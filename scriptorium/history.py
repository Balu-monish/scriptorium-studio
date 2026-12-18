"""Project history with dulwich (W7.1-W7.2): one git repo per Studio project, no git install needed."""

from __future__ import annotations

import datetime as dt
import difflib

from dataclasses import dataclass
from pathlib import Path

from dulwich import porcelain
from dulwich.errors import NotGitRepository
from dulwich.file import FileLocked
from dulwich.objects import Commit
from dulwich.repo import Repo

from scriptorium.yamlio import StudioError, writeText

FALLBACK_IDENTITY = b"Studio <studio@localhost>"
GITIGNORE = "Books/*/meta/\nExports/\n"
LOCKED = ("The history is in use by another git program ({lock} exists). Close it and try again; "
          "if no git program is running, delete that file.")


@dataclass(frozen=True)
class Version:
    sha: str
    when: dt.datetime
    message: str


def openRepo(path: Path, create: bool = True) -> Repo:
    """The project's repo; created (with the plan's .gitignore) if missing and create is set."""
    try:
        return Repo(str(path))
    except NotGitRepository:
        if not create:
            raise StudioError(f"{path} has no history yet") from None
    repo = porcelain.init(str(path))
    ignore = path / ".gitignore"
    if not ignore.exists():
        writeText(ignore, GITIGNORE, "\n", path)
    return repo


def _identity(repo: Repo) -> bytes:
    config = repo.get_config_stack()
    try:
        name = config.get((b"user",), b"name")
    except KeyError:
        return FALLBACK_IDENTITY
    try:
        email = config.get((b"user",), b"email")
    except KeyError:
        email = b""
    return name + b" <" + email + b">"


def _rel(p: str | bytes) -> str:
    return (p.decode("utf-8") if isinstance(p, bytes) else str(p)).replace("\\", "/")


def pending(path: Path) -> list[str]:
    """Paths (relative, '/') with changes not yet committed, untracked included."""
    try:
        repo = openRepo(path, create=False)
    except StudioError:
        return []
    with repo:
        st = porcelain.status(repo)
        out = {_rel(p) for p in st.unstaged}
        out |= {_rel(p) for kind in st.staged.values() for p in kind}
        out |= {_rel(p) for p in st.untracked}
    return sorted(out)


def commitAll(path: Path, message: str) -> str | None:
    """Commit every change in the project (as 'git add -A; git commit'). None if nothing changed."""
    with openRepo(path) as repo:
        st = porcelain.status(repo)
        untracked = [str(path / _rel(p)) for p in st.untracked]
        if not (untracked or st.unstaged or any(st.staged.values())):
            return None
        try:
            if untracked:
                porcelain.add(repo, untracked)
            who = _identity(repo)
            sha = porcelain.commit(repo, message.encode("utf-8"), author=who, committer=who, all=True)
        except FileLocked:
            raise StudioError(LOCKED.format(lock=path / ".git" / "index.lock")) from None
        return sha.decode() if isinstance(sha, bytes) else str(sha)


def fileHistory(path: Path, rel: str, limit: int = 200) -> list[Version]:
    """Commits that changed rel, newest first."""
    try:
        repo = openRepo(path, create=False)
    except StudioError:
        return []
    with repo:
        try:
            walker = repo.get_walker(paths=[rel.encode("utf-8")], max_entries=limit)
        except KeyError:  # no commits yet
            return []
        out = []
        for entry in walker:
            c: Commit = entry.commit
            when = dt.datetime.fromtimestamp(c.commit_time)
            out.append(Version(c.id.decode(), when, c.message.decode("utf-8", "replace").strip()))
        return out


def fileAt(path: Path, sha: str, rel: str) -> bytes | None:
    """The file's bytes in that commit, or None if it did not exist there."""
    with openRepo(path, create=False) as repo:
        commit = repo[sha.encode()]
        assert isinstance(commit, Commit)
        try:
            _, blob = repo[commit.tree].lookup_path(repo.object_store.__getitem__, rel.encode("utf-8"))
        except KeyError:
            return None
        return repo[blob].data


def _text(data: bytes | None) -> list[str]:
    if data is None:
        return []
    return data.decode("utf-8", "replace").replace("\r\n", "\n").splitlines(keepends=True)


def diff(old: bytes | None, new: bytes | None, oldName: str = "then", newName: str = "now") -> str:
    """Unified line diff, line endings ignored."""
    return "".join(difflib.unified_diff(_text(old), _text(new), oldName, newName))


def restore(path: Path, sha: str, rel: str) -> bytes:
    """Write rel as it was in sha, keeping the current file's line endings. Returns the text written.

    The current state is committed first, so a restore can itself be undone from the history.
    """
    data = fileAt(path, sha, rel)
    if data is None:
        raise StudioError(f"{rel} did not exist in that version")
    target = path / rel
    nl = "\n"
    if target.exists():
        nl = "\r\n" if b"\r\n" in target.read_bytes() else "\n"
    commitAll(path, f"Before restoring {rel}")
    text = data.decode("utf-8").replace("\r\n", "\n")
    writeText(target, text, nl, path)
    return text.replace("\n", nl).encode("utf-8")
