"""Fixed lore views (W6.5) and graph data (W6.6). No query language: one function per view."""

from __future__ import annotations

import re

from dataclasses import dataclass

from scriptorium.index import LoreIndex
from scriptorium.lore import LorePage
from scriptorium.schema import CARD_FIELDS, TYPES

_NUMBER = re.compile(r"-?\d+")
NO_REGION = "(no region)"


@dataclass(frozen=True)
class Row:
    key: str
    name: str
    cells: tuple[str, ...]


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if v not in (None, ""))
    return str(value)


def _empty(value: object) -> bool:
    return _text(value).strip() == ""


def _pages(index: LoreIndex, type_: str) -> list[LorePage]:
    return sorted((p for p in index.pages.values() if p.type == type_), key=lambda p: p.name.casefold())


def characters(index: LoreIndex) -> list[Row]:
    """Name, role, faction, home, books it appears in."""
    out = []
    for p in _pages(index, "character"):
        books = index.appearances.get(p.key, {})
        out.append(Row(p.key, p.name, (
            _text(p.get("role")), _text(p.get("faction")), _text(p.get("home")),
            ", ".join(books) if books else "",
        )))
    return out


def missingFields(page: LorePage) -> list[str]:
    """Key fields (the side-panel card's) that are still empty."""
    return [f for f in CARD_FIELDS.get(page.type, ()) if _empty(page.get(f))]


def unfinished(index: LoreIndex) -> list[Row]:
    """Pages with empty key fields, by type then name."""
    out = []
    for type_ in TYPES:
        for p in _pages(index, type_):
            if missing := missingFields(p):
                out.append(Row(p.key, p.name, (type_, ", ".join(missing))))
    return out


def placesByRegion(index: LoreIndex) -> list[tuple[int, Row]]:
    """Places as a tree: a place sits under its region (when the region is a place),
    regions that are not places are group headings (key ''), the rest go under NO_REGION.
    """
    places = _pages(index, "place")
    byName = {p.name: p for p in places}
    children: dict[str, list[LorePage]] = {}
    groups: dict[str, list[LorePage]] = {}
    roots: list[LorePage] = []
    for p in places:
        region = _text(p.get("region")).strip()
        if region and region in byName and region != p.name:
            children.setdefault(region, []).append(p)
        elif region:
            groups.setdefault(region, []).append(p)
        else:
            roots.append(p)

    out: list[tuple[int, Row]] = []
    seen: set[str] = set()

    def walk(p: LorePage, depth: int) -> None:
        if p.key in seen:  # a cycle of regions: show each place once
            return
        seen.add(p.key)
        out.append((depth, Row(p.key, p.name, (_text(p.get("climate")), _text(p.get("controlled-by"))))))
        for c in children.get(p.name, []):
            walk(c, depth + 1)

    for region in sorted(groups, key=str.casefold):
        out.append((0, Row("", region, ("", ""))))
        for p in groups[region]:
            walk(p, 1)
    tops = [p for p in roots if p.name in children]
    loose = [p for p in roots if p.name not in children]
    for p in tops:
        walk(p, 0)
    if loose:
        out.append((0, Row("", NO_REGION, ("", ""))))
        for p in loose:
            walk(p, 1)
    for p in places:  # places only reachable through a cycle
        if p.key not in seen:
            walk(p, 0)
    return out


def whenKey(when: str) -> tuple:
    """Sort key for an event's 'when': numbers in order (years, then month, day), then text.
    Events with no number come after, and events with no 'when' last.
    """
    text = when.strip()
    nums = tuple(int(n) for n in _NUMBER.findall(text.replace("–", "-")))
    if nums:
        return (0, nums, text.casefold())
    return (1 if text else 2, (), text.casefold())


def timeline(index: LoreIndex) -> list[Row]:
    """Events sorted by 'when': when, where, who."""
    events = sorted(
        _pages(index, "event"), key=lambda p: (whenKey(_text(p.get("when"))), p.name.casefold())
    )
    return [
        Row(p.key, p.name, (_text(p.get("when")), _text(p.get("where")), _text(p.get("who"))))
        for p in events
    ]


@dataclass(frozen=True)
class Edge:
    a: str
    b: str
    label: str


def graph(index: LoreIndex) -> tuple[list[str], list[Edge]]:
    """Page keys and edges: relationships (once per pair) and links to existing pages."""
    edges: list[Edge] = []
    pairs: set[frozenset[str]] = set()
    for key, rels in index.relations.items():
        for r in rels:
            pair = frozenset((key, r.other))
            if r.stated and pair not in pairs:
                pairs.add(pair)
                edges.append(Edge(key, r.other, r.kind))
    for lk in index.links:
        if lk.field == "relationships" or lk.target is None or lk.target == lk.source:
            continue
        edges.append(Edge(lk.source, lk.target, lk.field))
    nodes = sorted(index.pages, key=lambda k: (index.pages[k].type, index.pages[k].name.casefold()))
    return nodes, edges
