"""Studio helpers behind hooks 1, 2, 3 and 5 (see HOOKS.md)."""

from types import SimpleNamespace

from novelwriter.constants import nwHeadFmt
from novelwriter.enum import nwStatusShape

import scriptorium.hooks as hooks

from scriptorium.publication import ExportRules, ProseLine


def test_prose_line_hides_only_the_at_prefix():
    line = ProseLine("@nobody walked in.")
    assert line == "@nobody walked in."
    assert not line.startswith("@")
    assert not line.startswith("@nobody")
    assert not line.startswith(("# ", "@"))
    assert line.startswith("@", 0, 1)  # an explicit range is a real check, not a line-type test
    assert not line.startswith("#")
    assert line.startswith(("# ", "@no")) is False
    # Anything derived from it is a plain str again
    assert type(line.strip()) is str and line.strip().startswith("@")
    assert type(line[1:]) is str


def test_export_rules_lines():
    rules = ExportRules(privateScenes=False, mentions=True)
    assert isinstance(rules.line("@nobody walked in."), ProseLine)
    directive = rules.line("@pov: Mira")
    assert type(directive) is str and directive.startswith("@")
    plain = rules.line("Mira waited.")
    assert type(plain) is str
    assert type(ExportRules(privateScenes=True, mentions=False).line("@nobody")) is str


def test_export_rules_private_scene_titles():
    title, fmt = ExportRules(privateScenes=True, mentions=False).scene("SPOILER", f"* {nwHeadFmt.TITLE} *")
    assert title == "" and nwHeadFmt.TITLE not in fmt and fmt == "*  *"
    assert ExportRules(privateScenes=False, mentions=True).scene("Open", nwHeadFmt.TITLE) == ("Open", nwHeadFmt.TITLE)


def test_theme_files_are_studio_themes():
    names = [p.stem for p in hooks.themeFiles()]
    assert names == ["scriptorium_dark", "scriptorium_light", "scriptorium_sepia"]
    import tomllib

    for path in hooks.themeFiles():  # line endings depend on the checkout (core.autocrlf); check content
        main = tomllib.loads(path.read_text(encoding="utf-8"))["Main"]
        assert main["name"].startswith("Scriptorium ") and main["mode"] in ("light", "dark")


def test_bookmark_status_shape(qtbot):
    from novelwriter.core import status

    hooks.useBookmarkStatusShape()
    rect = status._SHAPES.getShape(nwStatusShape.STAR).boundingRect()
    assert (rect.left(), rect.top(), rect.right(), rect.bottom()) == (9, 3, 39, 45)


def test_start_library_only_replaces_the_first_welcome():
    shown = []
    main = SimpleNamespace(
        _studioStartup=True,
        studio=SimpleNamespace(session=SimpleNamespace(projects=lambda: ["one"])),
        library=SimpleNamespace(present=lambda: shown.append(True)),
    )
    assert hooks.startLibrary(main) is True and shown == [True]
    assert hooks.startLibrary(main) is False  # the menu and the library reach the dialog later
    main._studioStartup = True
    main.studio.session.projects = lambda: []
    assert hooks.startLibrary(main) is False  # no Studio projects yet: the welcome dialog
    assert hooks.startLibrary(SimpleNamespace()) is False  # opened from the command line


def test_studio_themes_replace_only_the_stock_defaults(monkeypatch):
    from novelwriter import CONFIG

    monkeypatch.setattr(CONFIG, "lightTheme", "default_light")
    monkeypatch.setattr(CONFIG, "darkTheme", "default_dark")
    assert hooks.studioThemes() == hooks.themeFiles()
    assert (CONFIG.lightTheme, CONFIG.darkTheme) == ("scriptorium_light", "scriptorium_dark")

    monkeypatch.setattr(CONFIG, "lightTheme", "scriptorium_sepia")  # the user's choice is kept
    hooks.studioThemes()
    assert CONFIG.lightTheme == "scriptorium_sepia"
