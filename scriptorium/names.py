"""Find lore names in text with an Aho-Corasick automaton."""

from __future__ import annotations

from collections.abc import Iterable

import ahocorasick

# W1 only: replaced by the project lore index in W2/W4.
DEMO_NAMES = ["Mira", "Kael", "the Ashwoman", "Emberfall", "Order of the Grey Lamp"]


class NameMatcher:

    def __init__(self, names: Iterable[str] = ()) -> None:
        self.setNames(names)

    def setNames(self, names: Iterable[str]) -> None:
        self._auto = ahocorasick.Automaton()
        for name in names:
            if name:
                self._auto.add_word(name, name)
        self._empty = len(self._auto) == 0
        if not self._empty:
            self._auto.make_automaton()

    def find(self, text: str) -> list[tuple[int, int, str]]:
        """Return (start, end, name) for whole-word, longest matches."""
        if self._empty or not text:
            return []
        out = []
        n = len(text)
        for end, name in self._auto.iter_long(text):
            start = end - len(name) + 1
            if start > 0 and text[start - 1].isalnum():
                continue
            if end + 1 < n and text[end + 1].isalnum():
                continue
            out.append((start, end + 1, name))
        return out

    def at(self, text: str, pos: int) -> str | None:
        """Return the name covering position pos, if any."""
        for start, end, name in self.find(text):
            if start <= pos <= end:
                return name
        return None


MATCHER = NameMatcher(DEMO_NAMES)
