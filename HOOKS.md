# Hook points into novelWriter

Base: novelWriter **v26.3** (`768781ba3`), branch `studio`. Limit: 5 hook points.
Every changed line in `novelwriter/` carries the marker `# SCRIPTORIUM HOOK <n>`:

```
git grep -n "SCRIPTORIUM HOOK"
```

| # | File | Where | Calls | Purpose |
|---|---|---|---|---|
| 1 | `novelwriter/editor/highlighter.py` | import at top; end of the `if rules:` branch of `GuiDocHighlighter.highlightBlock` | `scriptorium.hooks.highlightBlock(hl, text, offset, utf16Map)` | Mark lore names in prose, comments and list blocks. Headings and `@` meta lines are skipped. |
| 2 | `novelwriter/guimain.py` | end of "Connect Signals" in `GuiMain.__init__` | `scriptorium.hooks.attachMain(main)` | Add Studio widgets (Lore side panel dock) to the main window. |

Used: **2 / 5**.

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

| `scriptorium/dashboard.py` | `SHARED.project.tree.sumCounts()`, `nwProject.nwx` `<meta wordCount>`, `meta/sessions.jsonl` records | Live and saved word counts; writing sessions (W6) |
| `scriptorium/tools.py` | `docPanes.saveDocument()`, `manuscript.docbuild.DocumentBuilder`, `buildsettings.BuildCollection` / `BuildSettings`, `nwBuildFmt` | Commit and restore the open scene; export the open book (W7) |
| `setup/studio/ScriptoriumStudio.spec` | `config.py`: when frozen, `_appPath = Path(__file__).parent.parent`, assets in `assets/` beside the package | The exe bundles `novelwriter/assets` as `assets` (W9); recheck if upstream changes how it finds assets |
| `scriptorium/branding.py` (UI rework, not yet merged) | `CONFIG.appName`, `GuiAbout`, `GuiWelcome` | Window and dialog titles say Scriptorium Studio; `appName` is read only for the title and the QApplication name (set before branding runs) |
| `scriptorium/hooks.py` (import) | runs `maps.prepare()` when hook 1 imports it, before novelWriter creates the `QApplication` | Registers the `azgaar://` scheme for Maps (W8); no extra change to novelWriter |

The W4, W6, W7 and W8 tests (`tests/scriptorium/test_w*.py`) exercise these in the real window.
