"""One entry point: any copied item text (Korean or English) -> Item."""
import re
from functools import lru_cache

from .. import datastore
from . import korean, model


@lru_cache(maxsize=1)
def _base_names() -> tuple:
    try:
        names = {b['name'] for b in datastore.pob_items()['bases']}
    except Exception:
        return ()
    return tuple(sorted(names, key=len, reverse=True))


def base_in_name(name: str) -> str:
    """The item base inside a magic item's full name ('Heavy Dualstring Bow of the Bear' -> 'Dualstring Bow').
    Longest whole-word match wins; '' when no known base is in the name."""
    names = _base_names()
    if name in names:
        return name
    for b in names:
        if re.search(r'(?<![\w\'])' + re.escape(b) + r'(?![\w\'])', name):
            return b
    return ''


def read(text: str) -> model.Item:
    tr = korean.translate(text)
    item = model.parse(korean.strip_unknown(tr.english), language=tr.language)
    if item.rarity == 'Magic' and item.base:
        found = base_in_name(item.base)
        if found:
            item.base = found
    item.unknown_lines = list(tr.unknown_lines)
    item.translation = tr
    return item


def english_for_pob(item: model.Item) -> str:
    """English text to send to PoB2 (the translation without placeholder lines)."""
    tr = getattr(item, 'translation', None)
    return korean.strip_unknown(tr.english) if tr else item.raw
