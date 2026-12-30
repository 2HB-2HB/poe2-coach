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
def gem_names_now() -> dict:
    """English gem name -> the Korean name the 1.0 game client shows (poe2db kr gem lists, newest first, then the
    gem tooltips). The older translation data still has 0.x names for some gems (home 2026-12-25: "실명 I" for Surprise
    Attack, whose game name is "기습 공격"), so these win for gems."""
    out = {}
    for f in ('ko_gem_names_live.json', 'ko_gem_names_poe2db.json'):   # newest list first (tools/gem_names_live.py)
        try:
            for en, ko in load(f).items():
                if not en.startswith('_') and ko:
                    out.setdefault(en, ko)
        except OSError:
            pass
    try:
        for en, g in load('gem_tooltips.json')['gems'].items():
            if g.get('ko'):
                out.setdefault(en, g['ko'])
    except (OSError, KeyError):
        pass
    return out


def gem_name_clashes() -> dict:
    """Korean names two different gems share in the game ("고정" = Pin and Pinned): {ko: [en, ...]}."""
    seen = {}
    for en, ko in gem_names_now().items():
        seen.setdefault(ko, []).append(en)
    return {ko: sorted(ens) for ko, ens in seen.items() if len(ens) > 1}


def gem_aliases() -> dict:
    """Korean -> English for gems: game names first, then the older names (still read in old copies / guides).
    A name two gems share is left out (see gem_name_clashes): it is never turned into one of them by guess."""
    clash = gem_name_clashes()
    out = {ko: en for en, ko in gem_names_now().items() if ko not in clash}
    for ko, en in ko_names()['gems'].items():
        if ko not in clash:
            out.setdefault(ko, en)
    return out


def gem_by_grade(ko: str, text: str):
    """One gem of a shared Korean name, picked by the copy's "등급: N" line matching that gem's own grade;
    None when the copy has no grade or it fits zero / several of them."""
    import re
    m = re.search(r'등급:\s*(\d+)', text or '')
    if not m:
        return None
    try:
        tips = load('gem_tooltips.json')['gems']
    except (OSError, KeyError):
        return None
    hits = []
    for en in gem_name_clashes().get(ko, []):
        for kind, line in tips.get(en, {}).get('lines', []):
            g = re.match(r'등급:\s*(\d+)', line)
            if kind == 'prop' and g and g.group(1) == m.group(1):
                hits.append(en)
    return hits[0] if len(hits) == 1 else None


@lru_cache(maxsize=1)
def en_to_ko_names():
    names = ko_names()
    out = dict(gem_names_now())            # gems: the game's own 1.0 names first
    for group in ('bases', 'classes', 'uniques', 'gems'):
        for ko, en in names[group].items():
            if ko != en:                   # old data has a few untranslated English -> English rows
                out.setdefault(en, ko)
    out_bases = poe2db_bases()
    for en, ko in out_bases.items():
        out.setdefault(en, ko)
    try:                                   # names checked one by one on poe2db.tw/kr (price tab scan 2026-12-28)
        for en, ko in load('ko_names_poe2db.json').items():
            if not en.startswith('_'):
                out.setdefault(en, ko)
    except (OSError, ValueError):
        pass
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


def fold(name: str) -> str:
    """Name without accents, case-folded (PoB2 "Morrigan's Insight" vs the game's "Mórrigan's Insight")."""
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFKD', name or '') if not unicodedata.combining(c)).casefold()


@lru_cache(maxsize=1)
def _folded_ko_names():
    out = {}
    for en, ko in en_to_ko_names().items():
        out.setdefault(fold(en), ko)
    return out


def ko_name(en: str) -> str:
    names = en_to_ko_names()
    if en in names:
        return names[en]
    return _folded_ko_names().get(fold(en), en)
