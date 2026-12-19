"""Local, verified Studio project snapshots. Never replace an existing project."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
import shutil
from scriptorium.project import Project, BAD_NAME
from scriptorium.yamlio import StudioError, dumpYaml


def destination(root, title):
    title = title.strip()
    if (not title or title.endswith(".") or BAD_NAME.search(title)
            or any(ord(c) < 32 for c in title) or Path(title).is_reserved()):
        raise StudioError("Choose a valid folder name.")
    dest = root.resolve() / title
    if dest.exists() or dest.is_symlink():
        raise StudioError("That folder already exists. Choose a different name.")
    return dest


def create(root, title, language="en-GB"):
    dest = destination(root, title)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        p = Path(temp) / "new"
        p.mkdir()
        (p/"Books").mkdir()
        (p/"Lore").mkdir()
        (p/"project.yaml").write_text(dumpYaml({"title": title.strip(), "language": language,
                                                "status": "drafting"}), encoding="utf-8")
        (p/"books.yaml").write_text("books: []\n", encoding="utf-8")
        Project(p)
        p.rename(dest)
    return dest


def linked(p):
    return p.is_symlink() or p.is_junction()


def inventory(root):
    files = {}
    if linked(root) or not root.is_dir():
        raise StudioError("Choose a regular project folder.")
    def visit(folder):
        for p in folder.iterdir():
            if linked(p):
                raise StudioError(f"Linked files and folders are not supported: {p.name}")
            name = p.relative_to(root).as_posix()
            if p.is_dir():
                files[name] = None
                visit(p)
            elif p.name != "nwProject.lock":
                if not p.is_file():
                    raise StudioError(f"Cannot copy {p.name}")
                with p.open("rb") as stream:
                    files[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    visit(root)
    return files


def copyChecked(source, dest, files):
    if dest.resolve().is_relative_to(source.resolve()):
        raise StudioError("Select a backup location outside this project.")
    dest.mkdir()
    for name in sorted(files):
        src = source / name
        if linked(src) or not src.resolve().is_relative_to(source.resolve()):
            raise StudioError("Source changed during copy.")
        if files[name] is None:
            (dest/name).mkdir()
        else:
            shutil.copyfile(src, dest/name)
    if inventory(dest) != files or inventory(source) != files:
        raise StudioError("Verification failed. No copy was published.")
    Project(dest)


def backup(source, root):
    if root.resolve().is_relative_to(source.resolve()):
        raise StudioError("Choose a location outside this project.")
    dest = destination(root, source.name + datetime.now().strftime(" backup %Y%m%d-%H%M%S-%f"))
    files = inventory(source)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        bundle = Path(temp)/"bundle"
        bundle.mkdir()
        copyChecked(source, bundle/"project", files)
        (bundle/"snapshot.json").write_text(json.dumps({"name": source.name, "files": files}), encoding="utf-8")
        bundle.rename(dest)
    return dest


def restore(bundle, root):
    source = bundle/"project"
    manifest = bundle/"snapshot.json"
    if not manifest.is_file() or linked(manifest):
        raise StudioError("Choose a Studio backup folder containing snapshot.json.")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = inventory(source)
    if not isinstance(data, dict) or files != data.get("files") or "project.yaml" not in files:
        raise StudioError("The backup is incomplete or changed. Nothing was restored.")
    if root.resolve().is_relative_to(bundle.resolve()):
        raise StudioError("Choose a project folder outside the backup.")
    name = data.get("name")
    if not isinstance(name, str):
        raise StudioError("Invalid project name.")
    dest = destination(root, name + datetime.now().strftime(" restored %Y%m%d-%H%M%S-%f"))
    with tempfile.TemporaryDirectory(dir=root) as temp:
        copyChecked(source, Path(temp)/"restored", files)
        (Path(temp)/"restored").rename(dest)
    return dest
