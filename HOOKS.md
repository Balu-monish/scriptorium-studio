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
