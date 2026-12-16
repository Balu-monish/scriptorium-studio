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

## Run

```
.venv\Scripts\python novelWriter.py
```

## Test

```
.venv\Scripts\python -m pytest tests\scriptorium -s -q    # Studio tests (prints speed figures)
.venv\Scripts\python -m pytest tests -q                   # full suite
```

## Git layout

- Remote `upstream` = novelWriter. Studio work is on branch `studio`, starting at tag `v26.3`.
- Studio code: `scriptorium/`. Tests: `tests/scriptorium/`. Hooks: see `HOOKS.md`.
- Rebase only on purpose: `git fetch upstream --tags`, `git rebase <new tag>`, then run the regression check in `HOOKS.md`.
