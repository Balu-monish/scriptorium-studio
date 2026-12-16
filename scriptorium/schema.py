"""Lore page types and their fields (PLAN §3)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LoreType:
    name: str
    folder: str
    fields: tuple[str, ...]
    links: dict[str, str] = field(default_factory=dict)  # field -> target type
    lists: frozenset[str] = frozenset()


COMMON = ("type", "name", "aliases")

TYPES = {
    t.name: t for t in (
        LoreType(
            "character", "characters",
            COMMON + (
                "role", "want", "need", "motivation", "fear", "flaw", "secret", "voice",
                "tone-with-others", "arc-start", "arc-end", "relationships", "faction",
                "home", "portrait", "first-appearance",
            ),
            links={"faction": "faction", "home": "place"},
            lists=frozenset({"aliases", "relationships"}),
        ),
        LoreType(
            "place", "places",
            COMMON + (
                "region", "map", "climate", "controlled-by", "economy", "culture-religion",
                "dangers", "senses", "scenes",
            ),
            links={"region": "place", "controlled-by": "faction"},
            lists=frozenset({"aliases"}),
        ),
        LoreType(
            "faction", "factions",
            COMMON + ("goal", "leader", "resources", "allies", "enemies", "public-face", "hidden-truth"),
            links={"leader": "character", "allies": "faction", "enemies": "faction"},
            lists=frozenset({"aliases", "allies", "enemies"}),
        ),
        LoreType(
            "system", "systems",
            COMMON + ("kind", "rules", "costs-limits", "who-can-use", "story-consequences"),
            lists=frozenset({"aliases"}),
        ),
        LoreType(
            "event", "events",
            COMMON + ("when", "where", "who", "what", "consequences"),
            links={"where": "place", "who": "character"},
            lists=frozenset({"aliases", "who"}),
        ),
    )
}

# Relationship kinds whose other side differs; anything else is symmetric.
INVERSE = {
    "parent": "child", "child": "parent",
    "mother": "child", "father": "child",
    "mentor": "student", "student": "mentor",
    "leader": "follower", "follower": "leader",
    "employer": "employee", "employee": "employer",
}

# Fields on the short card in the side panel (W4.4).
CARD_FIELDS = {
    "character": ("role", "want", "flaw", "voice"),
    "place": ("region", "controlled-by", "climate", "dangers"),
    "faction": ("goal", "leader", "public-face"),
    "system": ("kind", "rules", "costs-limits"),
    "event": ("when", "where", "who", "what"),
}

BODY_TEMPLATE = "## Changes by book\n"
