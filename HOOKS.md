# Hook points into novelWriter

Base: novelWriter **v26.3** (`768781ba3`), branch `studio`. Limit: 5 hook points.
Every changed line in `novelwriter/` carries the marker `# SCRIPTORIUM HOOK <n>`:

```
git grep -n "SCRIPTORIUM HOOK"
```

| # | File | Where | Calls | Purpose |
|---|---|---|---|---|
| 1 | `novelwriter/editor/highlighter.py` | import at top; before the `@` branch, at the end of the `if rules:` branch, and after it in `GuiDocHighlighter.highlightBlock` | `scriptorium.hooks.blockText(hl, text)`, `highlightBlock(hl, text, offset, utf16Map)`, `readingFormat(hl, text, utf16Map)` | Mark lore names in prose, comments and list blocks; headings and `@` meta lines are skipped. A block that starts with a resolved lore mention (`@kael came home.`) is prose, not a keyword line (see `ProseLine` below). Hide markup in the Live Preview reading mode. |
| 2 | `novelwriter/guimain.py` | end of "Connect Signals" in `GuiMain.__init__`; before the welcome dialog in `postLaunchTasks`; top of `showWelcomeDialog` | `scriptorium.hooks.attachMain(main)`, `startLibrary(main)` | Add Studio widgets (Lore side panel dock, workspace, library, reading, tools) to the main window. At start-up (no project from the command line) show the Studio library instead of the welcome dialog; later calls from the menu or the library still open the dialog. |
| 3 | `novelwriter/core/index.py`, `novelwriter/editor/runnables.py`, `novelwriter/formats/tokenizer.py` | import at top of each; after both `standardCounter` calls in `Index`; before the job in `WordCounterDispatcher.dispatch`; after the text load in `Tokenizer.setText`, before the line loop, at its top and in the scene heading branch of `Tokenizer.tokenizeText` | `scriptorium.hooks.countText`, `liveCountText`, `exportText`, `exportRules` (rules in `scriptorium/publication.py`) | Studio text rules for Studio books only: counts leave out private scene titles (`###`) and count `@handles` as names; exports replace resolved `@handles` with names, never print a private scene title, and keep a line that starts with an unresolved `@handle` as prose. |
| 4 | `novelwriter/guimain.py`, `novelwriter/editor/docpanes.py`, `novelwriter/editor/editor.py` | import at top; after `saveDocument` in `GuiMain.closeProject`; before the project close in `GuiMain.closeMain`; in `GuiDocPanes.closeDocument` and `openDocument`; the save-failed branch of `GuiDocEditor.saveText` | `scriptorium.hooks.canCloseProject`, `canQuit`, `keepDocument`, `documentOpened`, `saveFailed` | Save, recovery and close guards. A document whose save failed stays open (so does its project). Unsaved Lore edits stay in the Lore session instead, which refuses to follow a project switch and vetoes the window close. Quitting with nothing unsaved never stops; with unsaved work it asks, and "quit anyway" closes the window. A failed save keeps a recovery draft, offered when the document is opened again. |
| 5 | `novelwriter/gui/theme.py` | import at top; after the theme folders are listed in `GuiTheme.initThemes` | `scriptorium.hooks.studioThemes()` | List the Studio themes (`scriptorium/assets/themes/`) before novelWriter loads the configured theme, and make them the defaults while novelWriter's stock defaults are configured (one theme load at start-up). Registering them later is too late: `loadTheme` resets an unknown configured theme to the default. |

Used: **5 / 5**. No hook points are left: a new one needs Monish's decision.

## Regression check (before and after any rebase)

```
.venv\Scripts\python -m pytest tests\scriptorium tests\editor tests\test_guimain.py -q
```

## Other novelWriter internals Studio relies on (no code change, but check on rebase)

| Used in | Internal | Why |
|---|---|---|
| `scriptorium/controller.py` | `GuiMain.openProject`, `closeProject(isYes=True)`, `docPanes.openDocument` | Switch books from the Studio bar; jump to an appearance |
| `scriptorium/controller.py` | `SHARED.indexAvailable`, `SHARED.spellLanguageChanged` signals; `SHARED.hasProject` | Follow projects opened from novelWriter's own menu; re-add lore words. **Order matters:** `NWProject.openProject` loads the index (emitting `indexAvailable`) before it sets `_valid`, so the handler re-runs on the next event-loop turn while `hasProject` is False (fixed 18 Dec, `6a6e7f9`) |
| `scriptorium/controller.py` | `docEditor._qDocument.syntaxHighlighter.rehighlight()`, `docEditor.spellCheckDocument()`, `docEditor.docTextChanged` | Refresh highlights and spelling when lore names change |
| `scriptorium/controller.py` | `SHARED._spelling`, `SpellEnchant._enchant.remove_from_session`, `._userDict`, `._cache` | Forget a closed project's names (Enchant keeps session words across reloads) |
| `scriptorium/controller.py` | `docEditor.toggleSpellCheck`, `spellCheckStateChanged`, `SHARED.updateSpellCheckLanguage`, `project.data.setSpellLang` | Project language and spell check for books (W5.2) |
| `scriptorium/controller.py` | `docEditor.viewport()` context-menu events (filtered before novelWriter's menu) | Harper right-click menu; anything else falls through to novelWriter |
| `scriptorium/books.py` | `ProjectBuilder.buildProject`, `nwProject.nwx` `<item>` order, `content/*.md` | Create books; document order for "first appeared" |
| `scriptorium/hooks.py` (`useBookmarkStatusShape`) | `novelwriter.core.status._SHAPES._cache` | The STAR status shape is drawn as a bookmark by seeding the shape cache from hook 2; the stored key stays `STAR` |
| `scriptorium/publication.py` (`ProseLine`) | novelWriter tests line types with `str.startswith` in `GuiDocHighlighter.highlightBlock` and `Tokenizer.tokenizeText` | Hooks 1 and 3 pass a `str` subclass that answers False to `startswith('@')`, so a mention line is read as prose without changing novelWriter's conditions. Recheck if upstream tests the first character another way (`text[0]`, a regex) |
| `scriptorium/dashboard.py` | `SHARED.project.tree.sumCounts()`, `nwProject.nwx` `<meta wordCount>`, `meta/sessions.jsonl` records | Live and saved word counts; writing sessions (W6) |
| `scriptorium/tools.py` | `docPanes.saveDocument()`, `manuscript.docbuild.DocumentBuilder`, `buildsettings.BuildCollection` / `BuildSettings`, `nwBuildFmt` | Commit and restore the open scene; export the open book (W7) |
| `setup/studio/ScriptoriumStudio.spec` | `config.py`: when frozen, `_appPath = Path(__file__).parent.parent`, assets in `assets/` beside the package | The exe bundles `novelwriter/assets` as `assets` (W9); recheck if upstream changes how it finds assets |
| `scriptorium/branding.py` | `CONFIG.appName`, `GuiAbout`, `GuiWelcome` | Window and dialog titles say Scriptorium Studio; `appName` is read only for the title and the QApplication name (set before branding runs) |
| `scriptorium/hooks.py` (import) | runs `maps.prepare()` when hook 1 imports it, before novelWriter creates the `QApplication` | Registers the `azgaar://` scheme for Maps (W8); no extra change to novelWriter |

The W4, W6, W7 and W8 tests (`tests/scriptorium/test_w*.py`) and the UI tests (`test_m*.py`, `test_workspace_ui.py`, `test_close_guards.py`) exercise these in the real window.
