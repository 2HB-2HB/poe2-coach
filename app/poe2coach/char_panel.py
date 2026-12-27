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
    s = re.sub(r'[=~_:;\'"`|]+$', '', s).strip()          # trailing OCR specks ("360=", home 2026-12-27)
    if kind != 'n':
        s = re.sub(r'(?<=\d)0/0', '%', s)                 # "%" read as "0/0" ("760/0" = 76%)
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
    out, boxes = {}, {}
    for key, (label, kind) in LABELS.items():
        got = []
        for r in rows:
            t = _sq(r[4])
            junk = t.find(label)
            if junk < 0 or junk > 2 or (junk and not t.endswith(label)):
                continue                                 # icon specks before a label only ("2시 화염")
            t = t[junk:]
            if t != label and not re.match(r'[\d\-(]', t[len(label):]):
                continue                                 # "생명력재생" etc.: another line starting with the word
            h = max(1, r[3] - r[1])
            rest = re.sub(r'^.*?' + r'\s*'.join(map(re.escape, label)), '', r[4], count=1).strip()
            v = _value(kind, rest) if rest else None
            vbox = r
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
                            best = (d, ov, o)
                v, vbox = (best[1], best[2]) if best else (None, r)
            if v is not None:
                got.append((r[1], v, vbox))
        if not got:
            continue
        got.sort(key=lambda g: g[0])
        values = {repr(g[1]) for g in got}
        out[key] = got[0][1]                             # two different readings: the top (icon) one if the
        boxes[key] = got[0][2]                           # "최대 ..." line below agrees, else nothing
        if len(values) > 1:
            out['_clash_' + key] = True
    shared = {}                                          # one value box claimed by two labels (one value lost):
    for key, b in boxes.items():                         # whose it is isn't known, so neither is kept (review 1de58fd)
        shared.setdefault(id(b), []).append(key)
    for keys in shared.values():
        if len(keys) > 1:
            for key in keys:
                out.pop(key, None)
                out.pop('_clash_' + key, None)
                boxes.pop(key, None)
    _fill_grid(rows, out, boxes)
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


# where the values sit on the window: attributes in one column, resistances in a 2x2 grid
STACK = ['str', 'dex', 'int']
GRID = [['fire', 'cold'], ['lightning', 'chaos']]


def _mid(b):
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _box_at(rows, kind, x, y, h, used):
    """The one value box of this kind around (x, y) (OCR lost its label, e.g. "힘" or "번개")."""
    near = []
    for o in rows:
        if id(o) in used:
            continue
        v = _value(kind, o[4])
        if v is None:
            continue
        ox, oy = _mid(o)
        if abs(oy - y) < 0.6 * h and abs(o[0] - x) < 2.5 * h:
            near.append((o, v))
    return near[0] if len(near) == 1 else None


def _fill_grid(rows, out, boxes):
    """A value whose label OCR lost is found from where its neighbours' values sit (same column / same row)."""
    used = {id(b) for b in boxes.values()}
    known = [k for k in STACK if k in boxes and boxes[k] is not None and _value('n', boxes[k][4]) is not None]
    if len(known) >= 2:
        (k0, k1) = known[:2]
        i0, i1 = STACK.index(k0), STACK.index(k1)
        y0, y1 = _mid(boxes[k0])[1], _mid(boxes[k1])[1]
        step = (y1 - y0) / (i1 - i0)
        h = max(1, boxes[k0][3] - boxes[k0][1])
        for i, k in enumerate(STACK):
            if k not in out and step > h:
                hit = _box_at(rows, 'n', boxes[k0][0], y0 + (i - i0) * step, h, used)
                if hit:
                    out[k], boxes[k] = hit[1], hit[0]
                    used.add(id(hit[0]))
    for r, line in enumerate(GRID):
        for c, k in enumerate(line):
            if k in out:
                continue
            row_mate = GRID[r][1 - c]
            col_mate = GRID[1 - r][c]
            if row_mate in boxes and col_mate in boxes and _value('res', boxes[row_mate][4]) is not None \
                    and _value('res', boxes[col_mate][4]) is not None:
                h = max(1, boxes[row_mate][3] - boxes[row_mate][1])
                hit = _box_at(rows, 'res', boxes[col_mate][0], _mid(boxes[row_mate])[1], h, used)
                if hit:
                    out[k], boxes[k] = hit[1], hit[0]
                    used.add(id(hit[0]))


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
