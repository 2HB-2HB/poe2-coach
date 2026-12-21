"""Build app/poe2coach/data/ko_tablet_stats.json: Korean <-> English mod wording of Precursor Tablets, which the
translation data (gw1108) lacks. Source: poe2db.tw /us and /kr base pages (ModsView JSON, same order in both).
Usage: python tools/tablet_mods.py <cache dir>   (pages are fetched once into the cache dir)"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from poe2coach.textutil import template  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'ko_tablet_stats.json'
BASES = ['Abyss Tablet', 'Breach Tablet', 'Delirium Tablet', 'Expedition Tablet', 'Irradiated Tablet',
         'Overseer Tablet', 'Ritual Tablet', 'Temple Tablet']
SPAN_RANGE = re.compile(r"<span class='mod-value'>\((-?[\d.]+)<span class=\"ndash\">—</span>(-?[\d.]+)\)</span>")


def page(cache, lang, base):
    f = Path(cache) / f'{lang}_{base.replace(" ", "_")}.html'
    if not f.exists():
        req = urllib.request.Request(f'https://poe2db.tw/{lang}/{base.replace(" ", "_")}')
        f.write_bytes(urllib.request.urlopen(req, timeout=30).read())
    return f.read_text(encoding='utf-8')


def lines(s):
    s = SPAN_RANGE.sub('#', s)
    s = re.sub(r'<br\s*/?>', '\n', s)
    s = html.unescape(re.sub(r'<[^>]+>', '', s))
    return [template(x) for x in s.split('\n') if x.strip()]


def mods(text):
    m = re.search(r'ModsView\((\{.*?\})\);', text, re.S)
    d = json.loads(m.group(1)) if m else {}
    out = []
    for key, v in d.items():
        if isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and x.get('str'):
                    out.append((key, x.get('Name', ''), lines(x['str'])))
    return out


def implicit(text):
    """The mechanic word of the tablet's own line ('Irradiated' / '방사능 노출')."""
    t = html.unescape(re.sub(r'<[^>]+>', '\n', re.sub(r'<script.*?</script>', '', text, flags=re.S)))
    ls = [x.strip() for x in t.split('\n') if x.strip()]
    for i, x in enumerate(ls[:-3]):
        if x == 'Tablet' and ls[i + 1] == 'Adds':
            return ls[i + 2]
        if x == '서판' and ls[i + 1] == '지도에':
            return ls[i + 2]
    return ''


def main(cache):
    Path(cache).mkdir(parents=True, exist_ok=True)
    pairs = {}
    for b in BASES:
        en, kr = mods(page(cache, 'us', b)), mods(page(cache, 'kr', b))
        if len(en) != len(kr):
            print('skip (lists differ)', b, len(en), len(kr))
            continue
        for (ke, _ne, le), (kk, _nk, lk) in zip(en, kr):
            if ke != kk or len(le) != len(lk):
                continue
            for e, k in zip(le, lk):
                if e.count('#') == k.count('#'):
                    pairs.setdefault(k, e)
        # the implicit: EN "Adds Irradiated to a Map" / "10 uses remaining", KR one line
        # "지도에 방사능 노출 추가, 잔여 사용 횟수 10회" (poe2db item box, same base page)
        ie, ik = implicit(page(cache, 'us', b)), implicit(page(cache, 'kr', b))
        if ie and ik:
            pairs.setdefault(f'지도에 {ik} 추가, 잔여 사용 횟수 #회', f'Adds {ie} to a Map, # uses remaining')
            pairs.setdefault(f'지도에 {ik} 추가', f'Adds {ie} to a Map')
    pairs.setdefault('잔여 사용 횟수 #회', '# uses remaining')
    OUT.write_text(json.dumps(dict(sorted(pairs.items())), ensure_ascii=False, indent=0), encoding='utf-8')
    print(OUT, len(pairs))


if __name__ == '__main__':
    main(sys.argv[1])
