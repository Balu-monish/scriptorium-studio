# Scriptorium Studio 1.0.0

The first full release: a private, offline writing studio for long fiction, built on novelWriter 26.3.
Windows 10/11, 64-bit. No installer, no account, no network.

## Install

1. Unzip `ScriptoriumStudio-1.0.0-win64.zip` somewhere permanent, for example `D:\Apps\`.
   Keep the folder whole: the exe needs its `_internal` folder.
2. Check the download first if you like: `Get-FileHash ScriptoriumStudio-1.0.0-win64.zip`
   must match `SHA256SUMS.txt`.
3. Start `ScriptoriumStudio.exe`. On first start choose your projects folder
   (Tools → Projects folder…). Settings are kept in `studio-settings.yaml` next to the exe.
4. Recommended: block Studio's outbound traffic once, from an admin PowerShell in the unzipped folder:
   `powershell -ExecutionPolicy Bypass -File firewall.ps1 -Apply -StudioDir .`
   Run it again whenever you move or update the folder.

Updating from an earlier build: unzip the new folder next to the old one, copy your
`studio-settings.yaml` across, then delete the old folder. Your projects are never inside it.

## What is in 1.0

- **Project library** at start-up; series, books, chapters and scenes; New project and New book.
- **Workspace:** one bar, adaptive side panels, a focus mode, and **Light, Dark and Sepia** themes.
- **Reading views:** Source, Live Preview and Clean, with @mentions and private scene titles that never
  reach an export or a word count.
- **Lore:** characters, places and more, with forms, mentions and a relationship graph.
- **Dashboard:** words, goals, progress, deadlines and pace for every project; writing hours.
- **History:** automatic commits at session end, Commit now, a diff view and safe restore.
- **Backups** with your own command, and recovery drafts if a save fails.
- **Export** to DOCX, ODT and PDF.
- **Maps:** a private, offline copy of Azgaar's Fantasy Map Generator; maps are saved with the book.
- **Grammar and style checks** offline (Harper).

## Known limits

- Windows only. The folder is about 700 MB, mostly Qt and its web engine.
- PDF export uses Qt; DOCX and ODT open in Word or LibreOffice.
- The firewall step needs an administrator once.

## Licence

GPLv3, like novelWriter it is built on (© Veronica Berglyd Olsen and contributors).
Bundled: Qt and PyQt6 (GPL), Azgaar's Fantasy Map Generator (MIT), Harper (Apache-2.0), Lucide icons (ISC).
