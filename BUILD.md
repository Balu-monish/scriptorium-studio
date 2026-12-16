# Build and run Scriptorium Studio from source

Pinned: **Python 3.12**, **novelWriter v26.3**, libraries in `requirements-studio.txt`.

## Set up (once)

```
cd D:\Projects\Scriptorium\app
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-studio.txt
```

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
