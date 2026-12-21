"""Lazy loaders for the bundled JSON data (built by tools/build_data.py)."""
import json
from functools import lru_cache

from .paths import DATA


@lru_cache(maxsize=None)
def load(name: str):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


def ko_stats():
    return load('ko_stats.json')


def ko_names():
    return load('ko_names.json')


def pob_items():
    return load('pob_items.json')


def passive_ko():
    return load('passive_ko.json')


@lru_cache(maxsize=1)
def en_to_ko_stats():
    """English template -> Korean template (first one wins), for showing mods in Korean."""
    out = {}
    for ko, en in ko_stats().items():
        out.setdefault(en.replace('+#', '#'), ko)
    try:
        extra = load('ko_extra_stats.json')     # hand-made Korean for 1.0 lines the translation data lacks
    except OSError:
        extra = {}
    for en, ko in extra.items():
        if not en.startswith('_'):
            out.setdefault(en, ko)
    for ko, en in tablet_stats().items():          # Precursor Tablet lines (poe2db, tools/tablet_mods.py)
        out.setdefault(en.replace('+#', '#'), ko)
    return out


@lru_cache(maxsize=1)
def tablet_stats() -> dict:
    """Korean -> English Precursor Tablet mod wording the translation data lacks."""
    try:
        return load('ko_tablet_stats.json')
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def en_to_ko_names():
    names = ko_names()
    out = {}
    for group in ('bases', 'classes', 'uniques', 'gems'):
        for ko, en in names[group].items():
            out.setdefault(en, ko)
    try:                                   # 1.0 gems the translation data lacks (Korean client names via poe2db)
        for en, ko in load('ko_gem_names_poe2db.json').items():
            if not en.startswith('_'):
                out.setdefault(en, ko)
    except OSError:
        pass
    out_bases = poe2db_bases()
    for en, ko in out_bases.items():
        out.setdefault(en, ko)
    try:                                   # official Korean item names (Exiled-Exchange-2 data, MIT): currency,
        for en, ko in load('ko_ee2_names.json')['names'].items():   # omens, runes, uniques the old data lacks
            out.setdefault(en, ko)
    except (OSError, KeyError):
        pass
    return out


@lru_cache(maxsize=1)
def poe2db_bases() -> dict:
    """English base -> Korean client name for 1.0 bases the translation data lacks (data/ko_bases_poe2db.json)."""
    try:
        return {en: ko for en, ko in load('ko_bases_poe2db.json').items() if not en.startswith('_')}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def en_to_ko_stats_folded():
    return {k.casefold(): v for k, v in reversed(list(en_to_ko_stats().items()))}


def ko_name(en: str) -> str:
    return en_to_ko_names().get(en, en)
