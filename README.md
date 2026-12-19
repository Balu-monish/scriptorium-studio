# Scriptorium Studio

A writing studio for long fiction series, built on a private fork of
[novelWriter](https://novelwriter.io) (v26.3). Books stay plain novelWriter projects; Studio adds
a shared Lore vault for the whole series, a calmer writing workspace, reading views, grammar
checking, a dashboard, history and backups, maps, and a Windows package.

<table>
  <tr>
    <td align="center" width="33%"><img src="media/runthrough-light.gif" alt="Run-through in the Light theme"><br><b>Light</b></td>
    <td align="center" width="33%"><img src="media/runthrough-dark.gif" alt="Run-through in the Dark theme"><br><b>Dark</b></td>
    <td align="center" width="33%"><img src="media/runthrough-sepia.gif" alt="Run-through in the Sepia theme"><br><b>Sepia</b></td>
  </tr>
</table>

<sub>Run-throughs recorded from the app window on a demo series (fictional characters Mira and
Kael): library, writing with lore names, Lore cards, reading views, Syntax panel, chapters and
books, Focus mode and preferences.</sub>

## What's new (December 2026)

**New interface (UI rework, milestones M1–M8)**
- **Project library** at start-up: covers or list, search, create, back up and restore projects,
  and resume the last book where you left off.
- **Workspace**: a tidier Studio bar, a Books menu, References and Focus toggles, panels that
  adapt to narrow windows, and saved, restorable layouts.
- **Three themes**: Scriptorium Light, Dark and Sepia (novelWriter's own themes still work).
- **Reading views** (the Aa button): *Source*, *Live Preview* (markup hidden except on the line you
  are editing) and *Clean* (a read-only page without comments, markup or private scene titles).
- **@mentions**: type `@kael` to name a lore page; Live Preview hides the `@`, Clean and exports
  print the page's name.
- **Private scene titles**: scene headings stay out of word counts and exports.
- **Recovery drafts**: if a document cannot be saved, a local draft is kept and offered when the
  document is opened again. Quitting with unsaved work asks first.
- **Workspace preferences**, Studio branding and icons.

**Also new (stages W6–W9)**
- **Dashboard**: words, goals, progress, deadlines and pace per book, writing hours, characters,
  unfinished items, places by region, a timeline and a relationship graph.
- **History and backups**: commit now, auto-commit at the end of a session, history with diff and
  restore, a backup command, and export of the open book to DOCX, PDF or ODT.
- **Maps**: a local copy of the Azgaar fantasy map generator, offline, saved into the World folder.
- **Package**: a one-folder Windows build (`ScriptoriumStudio.exe`) and a firewall check script.

## Features

- **Series projects**: several books (main books and spin-offs) share one Lore vault of Markdown
  pages with YAML front matter (characters, places, factions and more).
- **Lore in the editor**: names and aliases are recognised as you type; Ctrl+click pins a card;
  *Follow* tracks the latest mention; *Scene cast* lists who appears in the scene.
- **Book structure**: new books with title page, chapters and scenes in one step; *Add chapter*;
  arrange books by drag and drop.
- **Grammar**: Harper checks in a background thread, nearest paragraphs first; *Check scene* lists
  every issue. Hunspell keeps spelling.
- **Syntax panel** (Ctrl+Shift+Y): searchable novelWriter syntax in plain words; click inserts.
- Everything stays offline.

## Run from source

Windows, Python 3.12. Pinned libraries are in `requirements-studio.txt`.

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-studio.txt
.venv\Scripts\python novelWriter.py
```

Building the exe, the Harper binding and the Azgaar copy: see [BUILD.md](BUILD.md).

## Tests

```
.venv\Scripts\python -m pytest tests\scriptorium tests\editor tests\test_guimain.py -q   # Studio and regression set
.venv\Scripts\python -m pytest tests -q                                                 # full suite
```

## How Studio changes novelWriter

All Studio code lives in `scriptorium/`. novelWriter's own files change only at five marked hook
points (`# SCRIPTORIUM HOOK <n>`), listed in [HOOKS.md](HOOKS.md), and only by added lines, so the
fork can follow novelWriter releases. `setup/studio/hookcheck.py` checks this.

## Built on novelWriter

novelWriter is a plain text editor for novels, by Veronica Berglyd Olsen and contributors:
[novelwriter.io](https://novelwriter.io), [documentation](https://docs.novelwriter.io),
[source](https://github.com/vkbo/novelWriter). Scriptorium Studio is an independent fork and is not
affiliated with or supported by the novelWriter project; please do not report Studio issues there.

## Licence

Scriptorium Studio, like novelWriter, is licensed under the GNU General Public License v3; see
[LICENSE.md](LICENSE.md). Bundled assets and their licences are listed in [CREDITS.md](CREDITS.md).
Studio icons are from [Lucide](https://lucide.dev) (ISC licence, `scriptorium/assets/Lucide-LICENSE.txt`).
