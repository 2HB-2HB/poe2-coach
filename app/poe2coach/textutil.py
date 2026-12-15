"""Small text and number helpers shared by every module."""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

NUMBER_RE = re.compile(r'[+-]?\d+(?:\.\d+)?')


def clean(text: str) -> str:
    """NFKC, unify dashes, collapse whitespace."""
    text = unicodedata.normalize('NFKC', text).translate(str.maketrans('−–—', '---'))
    return re.sub(r'\s+', ' ', text).strip()


def norm(text: str) -> str:
    return clean(text).casefold()


def template(line: str) -> str:
    """'+(5-8) to Strength' or '+7 to Strength' -> '# to Strength'."""
    line = re.sub(r'\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)', '#', line)
    line = NUMBER_RE.sub('#', line)
    return clean(line).replace('+#', '#')


def numbers(line: str) -> list:
    return [float(x) for x in NUMBER_RE.findall(line)]


def to_decimal(value, label, *, minimum=None, positive=False, maximum=Decimal('1e12')):
    try:
        v = Decimal(str(value).strip().replace(',', ''))
    except (InvalidOperation, ValueError):
        raise ValueError(f'{label}: 숫자를 입력하세요.') from None
    if not v.is_finite() or (positive and v <= 0) or (minimum is not None and v < minimum) or v > maximum:
        raise ValueError(f'{label}: 범위를 벗어난 숫자예요.')
    return v


def pct(after, before):
    if not before:
        return None
    return (after / before - 1) * 100


def fmt_num(v, digits=1):
    if v is None:
        return '미확인'
    if abs(v) >= 1000:
        return f'{v:,.0f}'
    return f'{v:,.{digits}f}'.rstrip('0').rstrip('.') if digits else f'{v:,.0f}'


def fmt_pct(v):
    if v is None:
        return '미확인'
    return f'{v:+.1f}%'
