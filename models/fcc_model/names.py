"""Vendor ↔ Sleeper name keys and display aliases."""

from __future__ import annotations

import re

VENDOR_DISPLAY_NAME_ALIASES: dict[str, list[str]] = {
    "Hollywood Brown": ["Marquise Brown"],
    "Bam Knight": ["Zonovan Knight"],
    "Mitchell Tinsley": ["Mitch Tinsley"],
}

_SUFFIX_RE = re.compile(r"\s+(?:Jr\.?|Sr\.?|II|III|IV|V)\.?$", re.IGNORECASE)


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def strip_generational_suffix(name: str) -> str:
    return _SUFFIX_RE.sub("", name.strip()).strip()


def name_match_keys(name: str) -> list[str]:
    keys = {normalize_name(name)}
    stripped = strip_generational_suffix(name)
    if stripped != name:
        keys.add(normalize_name(stripped))
    return list(keys)


def vendor_name_variants(player_name: str) -> list[str]:
    variants = [player_name]
    aliases = VENDOR_DISPLAY_NAME_ALIASES.get(player_name)
    if aliases:
        variants.extend(aliases)
    return variants


def vendor_name_lookup_keys(player_name: str) -> list[str]:
    keys: set[str] = set()
    for variant in vendor_name_variants(player_name):
        keys.update(name_match_keys(variant))
    return list(keys)
