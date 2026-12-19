# Build and run Scriptorium Studio from source

Pinned: **Python 3.12**, **novelWriter v26.3**, libraries in `requirements-studio.txt`.

## Set up (once)

```
cd D:\Projects\Scriptorium\app
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-studio.txt
```

`requirements-studio.txt` installs the prebuilt Harper binding from `vendor\wheels\` (no Rust needed).

## Rebuild the Harper binding (only when bumping harper-core)

Source: `scriptorium\harper\` (PyO3, `harper-core = 3.2.0` pinned). Rust is not kept installed; reinstall it only for this.

```
:: Git Bash: install Rust (GNU toolchain, no Visual Studio needed)
curl -sSfLO https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-gnu/rustup-init.exe
rustup-init.exe -y --no-modify-path --default-host x86_64-pc-windows-gnu --profile minimal
export PATH="$HOME/.cargo/bin:$PATH"

.venv\Scripts\python -m pip install maturin
cd scriptorium\harper
..\..\.venv\Scripts\maturin build --release --target x86_64-pc-windows-gnu -o ..\..\vendor\wheels

:: then remove Rust and the build output
rustup self uninstall -y
rmdir /s /q target
```

Harper runs in a background thread (`scriptorium/grammar.py`); the binding releases the GIL while it checks
(harper-core built with its `concurrent` feature). Per-project ignores and words live in `<project>\grammar.yaml`.

## Maps: Azgaar copy (W8, once per Azgaar update)

Maps show a local build of Azgaar's Fantasy Map Generator (MIT) from `vendor\azgaar\` (git-ignored).
Pinned: **v1.162.0**, commit `90be2b47437036f02539b5c96d55883e779a03b3`, source zip SHA-256
`a947893498ad5327e3a948fe7c9423ce46ba36493d769b6adfff9889a42b0a33`. Needs Node 24 only for the build.

```
:: Git Bash, in a scratch folder (never inside app\)
curl -sL -o fmg.zip https://codeload.github.com/Azgaar/Fantasy-Map-Generator/zip/90be2b47437036f02539b5c96d55883e779a03b3
sha256sum fmg.zip            # must match the SHA-256 above
unzip -q fmg.zip && cd Fantasy-Map-Generator-90be2b47437036f02539b5c96d55883e779a03b3
ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm ci --ignore-scripts --no-audit --no-fund
npx vite build --mode electron       # desktop mode: relative paths, no analytics, no PWA
cp -r dist-electron/renderer/. <app>/vendor/azgaar/
```

Then delete the scratch folder. `settings azgaar-path` can point Studio at another copy.
The web view (`PyQt6-WebEngine`, pinned in `requirements-studio.txt`) serves it through the private
`azgaar://` scheme, blocks every other request and keeps its browser profile in memory only.

## Run

```
.venv\Scripts\python novelWriter.py
```

## Package: Scriptorium Studio exe (W9)

```
.venv\Scripts\python -m pip install -r requirements-build.txt     # PyInstaller, build only
.venv\Scripts\python -m PyInstaller --noconfirm --clean setup\studio\ScriptoriumStudio.spec
```

The spec is tracked although `.gitignore` has `*.spec` (an exception line keeps it; it was missing from the first W9 commit). A build from a clean `git archive` of the branch plus `vendor\azgaar\` was checked on 18 Dec.

Output: `dist\ScriptoriumStudio\ScriptoriumStudio.exe` with its `_internal\` folder (about 700 MB:
Qt and the web engine are most of it). It is one folder, not a single file: a one-file exe would
unpack itself into %TEMP% on every start. Copy the whole folder; settings are kept in
`studio-settings.yaml` next to the exe (Tools → Projects folder… on first start).
The version is in `scriptorium/__init__.py`, `setup\studio\version.txt` and shown on the Studio bar.

Then block its outbound traffic (admin PowerShell, once and after every move or update):

```
powershell -ExecutionPolicy Bypass -File setup\studio\firewall.ps1 -Apply -StudioDir <folder with the exe>
powershell -ExecutionPolicy Bypass -File setup\studio\firewall.ps1 -Check     # QW9.1, no admin needed
```

## Release pack (V1)

After building the exe:

```
.venv\Scripts\python setup\studio\release.py      # --dist <build folder> --out <folder>
```

Writes `release\ScriptoriumStudio-<version>-win64.zip` (one folder: the exe, `_internal\`, README, licence,
`RELEASE-NOTES.md`, `firewall.ps1`) and `SHA256SUMS.txt`. Settings, recovery drafts and logs that a real
session leaves next to the exe are never packed. `release\` is gitignored. Before a release: bump
`scriptorium/__init__.py`, `setup\studio\version.txt` and `setup\studio\RELEASE-NOTES.md` together
(`tests/scriptorium/test_v1_release.py` checks they agree), rebuild, pack, unzip once and start the exe.
Then tag `v<version>` on `studio` and attach the zip and `SHA256SUMS.txt` to a GitHub release
(`gh release create`). 1.0.0 was released on 19 Dec 2026 (zip 283 MB).

Before and after any novelWriter rebase: `.venv\Scripts\python setup\studio\hookcheck.py` (W9.3; `--repo <path>` checks another checkout, `--base <tag>` another upstream tag).

**Cleaning:** `git clean -X` deletes `dist\` and `vendor\azgaar\` (both gitignored). Delete `__pycache__`, `tests\_temp` and `.ruff_cache` by hand instead while they exist.

## Test

```
.venv\Scripts\python -m pytest tests\scriptorium -s -q    # Studio tests (prints speed figures)
.venv\Scripts\python -m pytest tests -q                   # full suite
```

## Git layout

- Remote `upstream` = novelWriter. Studio work is on branch `studio`, starting at tag `v26.3`.
- Studio code: `scriptorium/`. Tests: `tests/scriptorium/`. Hooks: see `HOOKS.md`.
- Rebase only on purpose: `git fetch upstream --tags`, `git rebase <new tag>`, then run the regression check in `HOOKS.md`.
