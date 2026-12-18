"""Maps (W8): a local Azgaar copy in a web view, offline, saving and loading .map files in World\\.

Azgaar is served from app\\vendor\\azgaar through a private URL scheme (no web server, no socket).
Every request that is not to that scheme, data: or blob: is blocked, and the browser profile lives
in memory only, so nothing is written outside the Projects root and app\\.
"""

from __future__ import annotations

import json
import mimetypes
import shutil

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QBuffer, QByteArray, QCoreApplication, QProcess, QUrl, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from scriptorium.project import Settings

if TYPE_CHECKING:
    from scriptorium.controller import StudioController

SCHEME = b"azgaar"
HOST = "app"
WORLD = "world"  # azgaar://app/world/<file> serves the open project's World folder
APP_DIR = Path(__file__).resolve().parent.parent / "vendor" / "azgaar"
ALLOWED = {"azgaar", "data", "blob"}
MIME = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".html": "text/html",
        ".json": "application/json", ".svg": "image/svg+xml", ".wasm": "application/wasm",
        ".map": "application/octet-stream", ".woff2": "font/woff2", ".woff": "font/woff"}

# Runs before Azgaar's own code: use downloads (which Studio routes to World\) instead of the
# File System Access API, and record each finished map so Studio and the tests can see it.
USER_SCRIPT = """
window.showSaveFilePicker = undefined;
window.showOpenFilePicker = undefined;
window.__studioMaps = 0;
window.addEventListener("map:generated", e => { window.__studioMap = e.detail; window.__studioMaps++; });
"""

PREPARED = False


def prepare() -> bool:
    """Register the scheme. Must run before the QApplication exists (from hook 1's import)."""
    global PREPARED  # noqa: PLW0603 (one-time process setup)
    if PREPARED:
        return True
    try:
        from PyQt6 import QtWebEngineWidgets  # noqa: F401 (sets up OpenGL sharing before the app starts)
        from PyQt6.QtWebEngineCore import QWebEngineUrlScheme
    except ImportError:
        return False
    if QCoreApplication.instance() is not None:
        return False
    s = QWebEngineUrlScheme(SCHEME)
    s.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    s.setDefaultPort(QWebEngineUrlScheme.SpecialPort.PortUnspecified.value)
    flags = QWebEngineUrlScheme.Flag
    s.setFlags(flags.SecureScheme | flags.LocalAccessAllowed | flags.CorsEnabled | flags.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(s)
    PREPARED = True
    return True


def appDir() -> Path:
    custom = Settings().data.get("azgaar-path")
    return Path(str(custom)) if custom else APP_DIR


def available() -> str | None:
    """None if Maps can run, else the reason."""
    if not PREPARED:
        return "Maps need PyQt6-WebEngine, set up when Studio starts (restart Studio)"
    if not (appDir() / "index.html").is_file():
        return f"Azgaar is not installed in {appDir()} (see BUILD.md)"
    return None


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def resolveRequest(urlPath: str, world: Path | None) -> Path | None:
    """The file for azgaar://app<urlPath>, or None. Never outside the app or World folder."""
    parts = [p for p in urlPath.split("/") if p]
    if parts[:1] == [WORLD]:
        if world is None:
            return None
        root, rel = world, parts[1:]
    else:
        root, rel = appDir(), parts or ["index.html"]
    target = root.joinpath(*rel)
    if not _inside(target, root) or not target.is_file():
        return None
    return target


def toolExe(name: str) -> str | None:
    """Krita or Inkscape, from PATH or the usual install folders."""
    found = shutil.which(name)
    if found:
        return found
    candidates = {
        "krita": [r"C:\Program Files\Krita (x64)\bin\krita.exe", r"C:\Program Files\Krita\bin\krita.exe"],
        "inkscape": [r"C:\Program Files\Inkscape\bin\inkscape.exe", r"C:\Program Files\Inkscape\inkscape.exe"],
    }
    return next((p for p in candidates.get(name, []) if Path(p).is_file()), None)


class MapsWindow(QWidget):
    """Azgaar in a window. Saves go to World\\; 'Open map' and place pages load from World\\."""

    saved = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, controller: StudioController, parent: QWidget | None = None) -> None:
        from PyQt6.QtCore import Qt

        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Maps")
        self.resize(1200, 800)
        self.controller = controller
        self.blocked: list[str] = []
        self.askSavePath = self._askSavePath  # tests replace these two
        self.askOpenPath = self._askOpenPath
        self._pending: str | None = None
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.openButton = QPushButton("Open map…")
        self.openButton.clicked.connect(lambda: self.openMap(None))
        self.kritaButton = QPushButton("Krita…")
        self.kritaButton.clicked.connect(lambda: self.launch("krita"))
        self.inkscapeButton = QPushButton("Inkscape…")
        self.inkscapeButton.clicked.connect(lambda: self.launch("inkscape"))
        for b, tool in ((self.kritaButton, "krita"), (self.inkscapeButton, "inkscape")):
            exe = toolExe(tool)
            b.setEnabled(exe is not None)
            name = tool.capitalize()
            b.setToolTip(f"Open a file from World\\ in {name}" if exe else f"{name} is not installed")
        self.label = QLabel()
        bar.addWidget(self.openButton)
        bar.addWidget(self.kritaButton)
        bar.addWidget(self.inkscapeButton)
        bar.addWidget(self.label, 1)
        lay.addLayout(bar)
        self.view = None
        reason = available()
        if reason:
            self.label.setText(reason)
            self.openButton.setEnabled(False)
            return
        self._setupView(lay)
        self.status.connect(self.label.setText)
        controller.session.projectChanged.connect(self._showWorld)
        self._showWorld()

    # Web view

    def _setupView(self, lay: QVBoxLayout) -> None:
        from PyQt6.QtWebEngineCore import (
            QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineUrlRequestInterceptor,
            QWebEngineUrlRequestJob, QWebEngineUrlSchemeHandler,
        )
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        window = self

        class Files(QWebEngineUrlSchemeHandler):
            def requestStarted(self, job: QWebEngineUrlRequestJob | None) -> None:  # noqa: N802 (Qt)
                if job is None:
                    return
                path = resolveRequest(job.requestUrl().path(), window.world())
                if path is None:
                    job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                    return
                buf = QBuffer(job)
                buf.setData(QByteArray(path.read_bytes()))
                mime = MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                job.reply(mime.encode(), buf)

        class OfflineOnly(QWebEngineUrlRequestInterceptor):
            def interceptRequest(self, info) -> None:  # noqa: N802 (Qt)
                url = info.requestUrl()
                if url.scheme() not in ALLOWED:
                    window.blocked.append(url.toString())
                    info.block(True)

        class Page(QWebEnginePage):
            def chooseFiles(self, mode, oldFiles, mimeTypes):  # noqa: N802 (Qt): file inputs start in World\
                path = window.askOpenPath()
                return [str(path)] if path else []

        self.profile = QWebEngineProfile(self)  # no storage name: in memory only
        self.files = Files(self.profile)
        self.interceptor = OfflineOnly(self.profile)
        self.profile.installUrlSchemeHandler(SCHEME, self.files)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.profile.downloadRequested.connect(self._download)
        script = QWebEngineScript()
        script.setName("studio")
        script.setSourceCode(USER_SCRIPT)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.profile.scripts().insert(script)
        self.page = Page(self.profile, self)
        self.view = QWebEngineView(self)
        self.view.setPage(self.page)
        self.view.loadFinished.connect(self._loaded)
        lay.addWidget(self.view, 1)
        self.loaded = False
        self.view.setUrl(QUrl(f"{SCHEME.decode()}://{HOST}/index.html"))

    def _loaded(self, ok: bool) -> None:
        self.loaded = ok
        if ok and self._pending:
            name, self._pending = self._pending, None
            self._loadIntoPage(name)

    # World folder

    def world(self) -> Path | None:
        project = self.controller.session.project
        return project.path / "World" if project else None

    def _showWorld(self) -> None:
        w = self.world()
        self.label.setText(f"Maps are saved in {w}" if w else "Open a project to save maps")

    # Saving (Azgaar downloads a file; Studio puts it in World\)

    def _askSavePath(self, suggested: str) -> Path | None:
        world = self.world()
        if world is None:
            return None
        world.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, "Save map", str(world / suggested))
        return Path(path) if path else None

    def _download(self, req) -> None:
        world = self.world()
        path = self.askSavePath(req.downloadFileName() or "map.map") if world else None
        project = self.controller.session.project
        if path is None or project is None or not _inside(path, project.path):
            req.cancel()
            self.status.emit("Not saved: maps are saved inside the project (World folder)")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        req.setDownloadDirectory(str(path.parent))
        req.setDownloadFileName(path.name)
        req.isFinishedChanged.connect(lambda: self._downloaded(req, path))
        req.accept()

    def _downloaded(self, req, path: Path) -> None:
        from PyQt6.QtWebEngineCore import QWebEngineDownloadRequest

        if req.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
            self.status.emit(f"Saved {path.name} in {path.parent.name}")
            self.saved.emit(str(path))
        else:
            self.status.emit(f"Not saved: {req.interruptReasonString()}")

    # Loading

    def _askOpenPath(self) -> Path | None:
        world = self.world()
        if world is None:
            return None
        world.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(self, "Open map", str(world), "Maps (*.map *.gz)")
        return Path(path) if path else None

    def openMap(self, name: str | None) -> bool:
        """Load World\\<name> (a place's map: field), or ask for one in World\\."""
        world = self.world()
        if self.view is None or world is None:
            self.status.emit(available() or "Open a project first")
            return False
        if name is None:
            path = self.askOpenPath()
            if path is None:
                return False
            if not _inside(path, world):
                self.status.emit("Choose a map in the project's World folder")
                return False
            name = path.resolve().relative_to(world.resolve()).as_posix()
        if resolveRequest(f"/{WORLD}/{name}", world) is None:
            self.status.emit(f"No map {name} in {world}")
            return False
        self.show()
        self.raise_()
        if self.loaded:
            self._loadIntoPage(name)
        else:
            self._pending = name
        return True

    def _loadIntoPage(self, name: str) -> None:
        """Fetch the file from World\\ and drop it on Azgaar, as dragging it in would."""
        url = f"{SCHEME.decode()}://{HOST}/{WORLD}/" + "/".join(QUrl.toPercentEncoding(p).data().decode()
                                                              for p in name.split("/"))
        js = (
            "(async () => { const r = await fetch(" + json.dumps(url) + "); const b = await r.blob();"
            " const f = new File([b], " + json.dumps(Path(name).name) + ");"
            " const dt = new DataTransfer(); dt.items.add(f);"
            " document.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));"
            " })();"
        )
        self.page.runJavaScript(js)
        self.status.emit(f"Opening {name}…")

    # Krita and Inkscape (W8.4)

    def launch(self, tool: str) -> bool:
        exe = toolExe(tool)
        if exe is None:
            return False
        world = self.world()
        args: list[str] = []
        if world is not None:
            world.mkdir(parents=True, exist_ok=True)
            path, _ = QFileDialog.getOpenFileName(self, f"Open in {tool.capitalize()}", str(world))
            if path:
                args = [path]
        return QProcess.startDetached(exe, args)[0]


class Maps:
    """Creates the maps window (and the web engine) only when first used."""

    def __init__(self, controller: StudioController, parent: QWidget | None) -> None:
        self.controller = controller
        self.parent = parent
        self._window: MapsWindow | None = None

    def window(self) -> MapsWindow:
        if self._window is None:
            self._window = MapsWindow(self.controller, self.parent)
            self._window.status.connect(self.controller.message)
        return self._window

    def show(self) -> MapsWindow:
        w = self.window()
        w.show()
        w.raise_()
        return w

    def openMap(self, name: str | None) -> bool:
        return self.window().openMap(name)


def attach(controller: StudioController, tools, panel) -> Maps:
    """Maps in the Tools menu; place pages' "Open map" (called from hook 2's attachMain)."""
    maps = Maps(controller, tools.window())
    tools.mapsAction = tools.menu().addAction("Maps", maps.show)
    panel.form.mapRequested.connect(maps.openMap)
    return maps
