"""The game's character window (C) read from ONE F6 picture: attributes, life/ES/mana/spirit, armour/evasion/block
and the four resistances (user 2026-12-27 "저항력이며 정신력 다 읽어와줘").

Works on the whole-window OCR line boxes [(left, top, right, bottom, text)] of the same picture. A label's value is
on the same line ("힘 49", "화염 76% (81%)"), right of it on the same row, or just below it (the big icons:
"생명력" over "1174"). A value is kept only when it is a clean number; life and energy shield are cross-checked with
the "최대 생명력 1174" lines further down when those are on screen. Anything unsure is left out, never guessed.
"""
from __future__ import annotations

import re

# key -> (Korean label on the window, kind)   kind: n = number, pct = percent, res = percent (uncapped %)
LABELS = {
    'str': ('힘', 'n'), 'dex': ('민첩', 'n'), 'int': ('지능', 'n'),
    'life': ('생명력', 'n'), 'es': ('에너지보호막', 'n'), 'mana': ('마나', 'n'), 'spirit': ('정신력', 'n'),
    'armour': ('방어도', 'pct'), 'evasion': ('회피', 'pct'), 'block': ('막기', 'pct'),
    'fire': ('화염', 'res'), 'cold': ('냉기', 'res'), 'lightning': ('번개', 'res'), 'chaos': ('카오스', 'res'),
}
ORDER = list(LABELS)
NAMES = {k: v[0] for k, v in LABELS.items()}
NAMES['es'] = '에너지 보호막'
MAX_LINES = {'life': '최대생명력', 'es': '최대에너지보호막'}
MIN_FOUND = 8               # fewer labels with values: not the character window (or too little of it read)

_NUM = r'(-?\d{1,3}(?:[,.]\d{3})+|-?\d+)'
_RES = re.compile(r'^(-?\d{1,3})\s*%\s*(?:\(\s*(-?\d{1,3})\s*%\s*\))?$')
_PCT = re.compile(r'^(\d{1,3})\s*%$')
_N = re.compile(r'^' + _NUM + r'$')


def _sq(s):
    return re.sub(r'\s+', '', s or '')


def _num(s):
    return int(re.sub(r'[,.]', '', s))


def _value(kind, s):
    """The value in s (the text after the label, or a box of its own) for this kind, or None."""
    s = (s or '').strip().replace('％', '%')
    if kind == 'res':
        m = _RES.match(s)
        if m:
            cur = int(m.group(1))
            return {'value': cur, 'max': int(m.group(2)) if m.group(2) is not None else None}
        return None
    if kind == 'pct':
        m = _PCT.match(s)
        return int(m.group(1)) if m else None
    m = _N.match(s.replace(' ', ''))
    return _num(m.group(1)) if m else None


def _panel_rows(rows, height):
    """Only the lines of the character window: the box around the "레벨 N" line (left panel of the game)."""
    lv = [r for r in rows if re.match(r'\s*(?:레벨|Level)\s*\d', r[4] or '')]
    if not lv:
        return []
    l0, t0 = lv[0][0], lv[0][1]
    return [r for r in rows if l0 - 0.15 * height <= r[0] <= l0 + 0.62 * height and t0 - 0.12 * height <= r[1]
            <= t0 + 0.62 * height]


def read(rows, height=1440) -> dict:
    """{key: value} for the character window in these OCR line boxes; {} when it isn't one (or too little read).
    Resistances are {'value': 76, 'max': 81}; armour/evasion/block are the window's percentages."""
    rows = [r for r in (rows or []) if len(r) >= 5 and r[4]]
    rows = _panel_rows(rows, height)
    if not rows:
        return {}
    out = {}
    for key, (label, kind) in LABELS.items():
        got = []
        for r in rows:
            t = _sq(r[4])
            if not t.startswith(label):
                continue
            if t != label and not re.match(r'[\d\-(]', t[len(label):]):
                continue                                 # "생명력재생" etc.: another line starting with the word
            h = max(1, r[3] - r[1])
            rest = re.sub(r'^\s*' + r'\s*'.join(map(re.escape, label)), '', r[4]).strip()
            v = _value(kind, rest) if rest else None
            if v is None:                                # the value in its own box: right on the row, or below
                best = None
                for o in rows:
                    if o is r:
                        continue
                    ov = _value(kind, o[4])
                    if ov is None:
                        continue
                    same_row = abs((o[1] + o[3]) / 2 - (r[1] + r[3]) / 2) < 0.6 * h and 0 <= o[0] - r[2] < 12 * h
                    cx, ocx = (r[0] + r[2]) / 2, (o[0] + o[2]) / 2
                    below = 0 <= o[1] - r[3] < 1.6 * h and abs(ocx - cx) < 2.5 * h
                    if same_row or below:
                        d = (o[0] - r[2]) if same_row else (o[1] - r[3]) + abs(ocx - cx)
                        if best is None or d < best[0]:
                            best = (d, ov)
                v = best[1] if best else None
            if v is not None:
                got.append((r[1], v))
        if not got:
            continue
        values = {repr(v) for _, v in got}
        if len(values) == 1:
            out[key] = got[0][1]
        else:                                            # two different readings: the top (icon) one if the
            out[key] = min(got)[1]                       # "최대 ..." line below agrees, else nothing
            out['_clash_' + key] = True
    for key, word in MAX_LINES.items():                  # cross-check with "최대 생명력 1174"
        for r in rows:
            t = _sq(r[4])
            if t.startswith(word) and not t[len(word):len(word) + 1].isalpha():
                v = _value('n', t[len(word):]) if t != word else None
                if v is None:                            # value in its own box further right on the same row
                    h = max(1, r[3] - r[1])
                    right = [(o[0], _value('n', o[4])) for o in rows if o is not r and 0 <= o[0] - r[2] < 40 * h
                             and abs((o[1] + o[3]) / 2 - (r[1] + r[3]) / 2) < 0.6 * h]
                    right = [x for x in sorted(right) if x[1] is not None]
                    v = right[0][1] if right else None
                if v is None:
                    continue
                if key not in out:
                    out[key] = v
                elif out[key] != v:
                    out.pop(key)
                out.pop('_clash_' + key, None)
                break
    for k in [k for k in out if k.startswith('_clash_')]:
        out.pop(k.replace('_clash_', ''), None)
        out.pop(k)
    return out if len(out) >= MIN_FOUND else {}


def summary(stats: dict) -> str:
    """One short line for status/cards: 생명력 1,174 · 보호막 4,798 · 마나 1,209 · 정신력 150 · 저항 76/72/69/85."""
    parts = []
    for k, name in (('life', '생명력'), ('es', '보호막'), ('mana', '마나'), ('spirit', '정신력')):
        if k in stats:
            parts.append(f'{name} {stats[k]:,}')
    res = [stats.get(k) for k in ('fire', 'cold', 'lightning', 'chaos')]
    if any(res):
        parts.append('저항 ' + '/'.join(str(r['value']) if r else '?' for r in res))
    return ' · '.join(parts)
