"""Find lore names in text with an Aho-Corasick automaton."""

from __future__ import annotations

from collections.abc import Iterable

import ahocorasick

POSSESSIVE = ("'s", "\u2019s")

# Used until a Studio project is open; then the project's lore names.
DEMO_NAMES = ["Mira", "Kael", "the Ashwoman", "Emberfall", "Order of the Grey Lamp"]


class NameMatcher:

    def __init__(self, names: Iterable[str] = ()) -> None:
        self.setNames(names)

    def setNames(self, names: Iterable[str]) -> None:
        self._auto = ahocorasick.Automaton()
        names = [n for n in names if n]
        for name in names:
            self._auto.add_word(name, (len(name), name))
        known = set(names)
        for name in names:
            # "the Ashwoman" also matches "The Ashwoman" at a sentence start
            upper = name[0].upper() + name[1:]
            if upper != name and upper not in known:
                self._auto.add_word(upper, (len(upper), name))
        self._empty = len(self._auto) == 0
        if not self._empty:
            self._auto.make_automaton()

    def find(self, text: str) -> list[tuple[int, int, str]]:
        """Return (start, end, name) for whole-word, longest matches."""
        if self._empty or not text:
            return []
        out = []
        n = len(text)
        for end, (length, name) in self._auto.iter_long(text):
            start = end - length + 1
            stop = end + 1
            if start > 0 and text[start - 1].isalnum():
                continue
            if text[stop:stop + 2] in POSSESSIVE and not (stop + 2 < n and text[stop + 2].isalnum()):
                stop += 2  # Mira's, Mira’s
            elif text[stop:stop + 1] in ("'", "\u2019") and name.endswith("s"):
                stop += 1  # Silas'
            elif stop < n and text[stop].isalnum():
                continue
            out.append((start, stop, name))
        return out

    def at(self, text: str, pos: int) -> str | None:
        """Return the name covering position pos, if any."""
        for start, end, name in self.find(text):
            if start <= pos <= end:
                return name
        return None


MATCHER = NameMatcher()
