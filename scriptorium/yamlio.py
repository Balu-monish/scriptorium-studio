"""YAML round-trip, front matter and safe file writes."""

from __future__ import annotations

import io
import os
import re
import time

from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import MarkedYAMLError, YAMLError
from ruamel.yaml.representer import RoundTripRepresenter

BOM = "\ufeff"


class StudioError(Exception):
    pass


class WriteError(StudioError):
    """The file could not be written (locked, full disk); safe to retry."""


_NULL_WORD = re.compile(r":[ \t]+(null|~)[ \t]*(#.*)?$", re.MULTILINE)


def yaml(nullWord: str | None = None) -> YAML:
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    if nullWord:
        # add_representer changes the class it is called on: use a private subclass,
        # or every later dump in the process would write nullWord too
        class _NullRepresenter(RoundTripRepresenter):
            pass

        _NullRepresenter.add_representer(
            type(None), lambda r, _: r.represent_scalar("tag:yaml.org,2002:null", nullWord)
        )
        y.Representer = _NullRepresenter
    return y


def nullWordOf(text: str) -> str | None:
    """'null' or '~' if the file writes empty values that way, else None."""
    m = _NULL_WORD.search(text)
    return m.group(1) if m else None


def loadYaml(text: str, where: str) -> Any:
    try:
        return yaml().load(text)
    except MarkedYAMLError as e:
        line = e.problem_mark.line + 1 if e.problem_mark else "?"
        raise StudioError(f"{where}: YAML error at line {line}: {e.problem}") from e
    except YAMLError as e:
        raise StudioError(f"{where}: YAML error: {e}") from e
    except (ValueError, OverflowError) as e:  # e.g. an impossible date such as 2027-02-30
        raise StudioError(f"{where}: YAML error: {e}") from e


def dumpYaml(data: Any, nullWord: str | None = None) -> str:
    buf = io.StringIO()
    yaml(nullWord).dump(data, buf)
    return buf.getvalue()


def readText(path: Path) -> tuple[str, str]:
    """Return (text with \\n line ends, original newline)."""
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), nl


def writeText(path: Path, text: str, nl: str, root: Path) -> None:
    """Atomic write, refusing anything outside root."""
    path = path.resolve()
    if not path.is_relative_to(root.resolve()):
        raise StudioError(f"Refusing to write outside {root}: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(text.replace("\n", nl).encode("utf-8"))
        for attempt in range(20):  # Windows: scanners briefly lock files
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise WriteError(f"Could not write {path}: {e}") from e


def splitFrontMatter(text: str, where: str) -> tuple[str, str, str]:
    """Split into (prefix, yaml, body); prefix is a BOM or empty."""
    prefix = BOM if text.startswith(BOM) else ""
    rest = text[len(prefix):]
    if not rest.startswith("---\n"):
        raise StudioError(f"{where}: no front matter (file must start with ---)")
    end = rest.find("\n---\n", 3)
    if end < 0:
        if rest.endswith("\n---"):
            end = len(rest) - 4
        else:
            raise StudioError(f"{where}: front matter is not closed with ---")
    return prefix, rest[4:end + 1], rest[end + 5:]


def joinFrontMatter(prefix: str, head: str, body: str) -> str:
    return f"{prefix}---\n{head}---\n{body}"
