"""One entry point: any copied item text (Korean or English) -> Item."""
from . import korean, model


def read(text: str) -> model.Item:
    tr = korean.translate(text)
    item = model.parse(korean.strip_unknown(tr.english), language=tr.language)
    item.unknown_lines = list(tr.unknown_lines)
    item.translation = tr
    return item


def english_for_pob(item: model.Item) -> str:
    """English text to send to PoB2 (the translation without placeholder lines)."""
    tr = getattr(item, 'translation', None)
    return korean.strip_unknown(tr.english) if tr else item.raw
