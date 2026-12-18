"""Hook regression check (W9.3): run before and after any novelWriter rebase.

    .venv\\Scripts\\python setup\\studio\\hookcheck.py [--base v26.3] [--no-tests] [--repo PATH]

1. Every changed line in novelwriter/ (against --base, default the upstream tag v26.3) carries
   '# SCRIPTORIUM HOOK <n>', and no upstream line was removed.
2. At most 5 hook numbers are used, and each is listed in HOOKS.md.
3. The regression tests from HOOKS.md pass.
Exit code 0 only if all pass.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKER = re.compile(r"# SCRIPTORIUM HOOK (\d+)")
LIMIT = 5
TESTS = ["tests/scriptorium", "tests/editor", "tests/test_guimain.py"]


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)


def markers() -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for line in git("grep", "-n", "SCRIPTORIUM HOOK", "--", "novelwriter").stdout.splitlines():
        if m := MARKER.search(line):
            out.setdefault(int(m.group(1)), []).append(line.split(":", 2)[0] + ":" + line.split(":", 2)[1])
    return out


def documented() -> set[int]:
    text = (ROOT / "HOOKS.md").read_text(encoding="utf-8")
    return {int(n) for n in re.findall(r"^\| (\d+) \| `novelwriter/", text, re.MULTILINE)}


def diffProblems(base: str) -> list[str] | None:
    """Changed lines without the marker, or None if base is not in this repo."""
    if git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0:
        return None
    problems = []
    current = ""
    for line in git("diff", "--unified=0", base, "--", "novelwriter").stdout.splitlines():
        if line.startswith("+++ "):
            current = line[6:]
        elif line.startswith(("--- ", "@@")):
            continue
        elif line.startswith("+") and line[1:].strip() and not MARKER.search(line):
            problems.append(f"{current}: added line without marker: {line[1:].strip()}")
        elif line.startswith("-") and line[1:].strip():
            problems.append(f"{current}: upstream line removed: {line[1:].strip()}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="v26.3", help="upstream novelWriter tag or commit (default v26.3)")
    ap.add_argument("--no-tests", action="store_true", help="skip the regression tests")
    ap.add_argument("--repo", type=Path, help="checkout to check (default: the one holding this script)")
    args = ap.parse_args(argv)
    global ROOT  # noqa: PLW0603 (one run per process)
    if args.repo:
        ROOT = args.repo.resolve()
    ok = True

    found = markers()
    print(f"Hook points in novelwriter/: {sorted(found)} ({len(found)} of {LIMIT})")
    for n, where in sorted(found.items()):
        print(f"  {n}: {', '.join(where)}")
    if len(found) > LIMIT:
        print(f"FAIL: more than {LIMIT} hook points")
        ok = False
    missing = set(found) - documented()
    if missing:
        print(f"FAIL: hook points not in HOOKS.md: {sorted(missing)}")
        ok = False

    problems = diffProblems(args.base)
    if problems is None:
        print(f"WARNING: base {args.base} is not in this repository; the line-by-line check was skipped")
    elif problems:
        print(f"FAIL: {len(problems)} changes to novelwriter/ are not marked hooks:")
        for p in problems[:50]:
            print("  " + p)
        ok = False
    else:
        print(f"Every change to novelwriter/ since {args.base} is a marked hook line")

    if not args.no_tests:
        cmd = [sys.executable, "-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider"]
        print("Running: " + " ".join(cmd[1:]))
        if subprocess.run(cmd, cwd=ROOT, check=False).returncode != 0:
            print("FAIL: regression tests")
            ok = False

    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
