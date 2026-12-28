"""Read Path of Building 2's generated Lua mod tables (plain text, nothing is executed).

Used to build data/mod_groups.json. PoB2 only says whether a mod can spawn (1/0), never how often.
"""
import re
from pathlib import Path

LINE = re.compile(r'^\s*\["(?P<id>[^"]+)"\]\s*=\s*\{(?P<body>.*)\},?\s*$')
STR = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _list(body, key):
    m = re.search(key + r'\s*=\s*\{([^}]*)\}', body)
    return m.group(1) if m else ''


def parse(path):
    out = {}
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        body = m.group('body')
        head = body.split('statOrder', 1)[0]
        typ = re.search(r'type = "([^"]*)"', head)
        affix = re.search(r'affix = "([^"]*)"', head)
        rest = re.sub(r'\b(type|affix) = "[^"]*",?', '', head)
        lines = [s.replace('\\n', ' / ') for s in STR.findall(rest)]
        keys = STR.findall(_list(body, 'weightKey'))
        vals = [int(x) for x in re.findall(r'-?\d+', _list(body, 'weightVal'))]
        lvl = re.search(r'\blevel = (\d+)', body)
        grp = re.search(r'\bgroup = "([^"]*)"', body)
        out[m.group('id')] = {
            'id': m.group('id'), 'type': typ.group(1) if typ else '', 'affix': affix.group(1) if affix else '',
            'lines': lines, 'level': int(lvl.group(1)) if lvl else 1, 'group': grp.group(1) if grp else m.group('id'),
            'spawn': list(zip(keys, vals)), 'tags': STR.findall(_list(body, 'modTags')),
        }
    return out


def can_roll(mod, base_tags):
    for tag, w in mod['spawn']:
        if tag in base_tags:
            return w > 0
    return False


def pool(mods, base_tags):
    """{(group, side): [mods best first]} of every prefix/suffix that can spawn on these tags."""
    out = {}
    for m in mods.values():
        if m['type'] in ('Prefix', 'Suffix') and can_roll(m, base_tags):
            out.setdefault((m['group'], m['type'].lower()), []).append(m)
    for v in out.values():
        v.sort(key=lambda m: -m['level'])
    return out
