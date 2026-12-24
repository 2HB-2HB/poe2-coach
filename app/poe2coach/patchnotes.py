"""Patch notes filtered to a build. Source: poe2db.tw version pages (they mirror GGG's official patch notes,
newest version first on the poe2db front page). Network only on the button press; pages are cached on disk.
No game reads. Lines are shown in Korean when the app ships a translation for that version (data/patch_ko/<v>.json,
our own unofficial translation: official Korean names only, other names kept in English); otherwise the original
English with a "아직 번역 없음" badge."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from . import datastore, paths

BASE = 'https://poe2db.tw'
INDEX = BASE + '/us/'
UA = {'User-Agent': 'POE2-Coach/1.0 (personal tool)'}

SECTION_KO = {
    'bug fixes': '버그 수정', 'support gem changes': '보조 젬 변경', 'skill gem changes': '스킬 젬 변경',
    'item changes': '아이템 변경', 'unique item changes': '고유 아이템 변경', 'endgame changes': '엔드게임 변경',
    'league changes': '리그 변경', 'monster changes': '몬스터 변경', 'quest changes': '퀘스트 변경',
    'user interface changes': 'UI 변경', 'general changes': '일반 변경',
    'general changes and improvements': '일반 변경·개선', 'passive skill tree changes': '패시브 트리 변경',
    'ascendancy changes': '전직 변경', 'class changes': '직업 변경', 'player changes': '플레이어 변경',
    'balance changes': '밸런스 변경', 'skill changes': '스킬 변경', 'unique items': '고유 아이템',
    'bow skill changes': '활 스킬 변경', 'crossbow skill changes': '석궁 스킬 변경', 'spear skill changes': '창 스킬 변경', 'crafting changes': '제작 변경', 'microtransaction changes': '유료 아이템 변경',
}


@dataclass
class Note:
    version: str            # '1.0.0b'
    title: str              # page title, e.g. '1.0.0b Patch Notes'
    section: str            # h2/h3 the line is under ('1.0.0b Hotfix 2', 'Bug Fixes', a skill name ...)
    text: str               # the original line
    parent: str = ''        # outer bullet for nested lists
    url: str = ''
    hits: list = field(default_factory=list)     # [(kind, english, korean)]

    @property
    def kind(self):
        """Rough kind of change (automatic, shown as such)."""
        t = self.text.lower()
        if t.startswith(('fixed ', 'fixes ')) or 'fixed a bug' in t:
            return '버그 수정'
        if 'previously' in t or re.search(r'\d', t):
            return '수치 변경'
        return '변경'

    @property
    def section_ko(self):
        whole = ko_line(self.version, self.section)
        if whole:
            return whole
        return ' · '.join(ko_line(self.version, p.strip()) or SECTION_KO.get(p.strip().lower(), p)
                          for p in self.section.split(' · '))

    @property
    def text_ko(self):
        """Korean line (our translation) or None."""
        return ko_line(self.version, self.text)

    @property
    def parent_ko(self):
        return ko_line(self.version, self.parent) if self.parent else ''


_KO = {}


def translation(version: str) -> dict:
    """{'_source', 'lines': {english: korean}} for a version, {} when the app has none."""
    if version not in _KO:
        try:
            d = datastore.load(f'patch_ko/{version}.json')
            _KO[version] = d if isinstance(d.get('lines'), dict) else {}
        except (OSError, ValueError):
            _KO[version] = {}
    return _KO[version]


def has_korean(version: str) -> bool:
    return bool(translation(version).get('lines'))


def ko_line(version: str, english: str):
    if not english:
        return None
    return (translation(version).get('lines') or {}).get(re.sub(r'\s+', ' ', english).strip())


def newest(notes) -> str | None:
    """The newest version among the notes ('1.0.1' > '1.0.0c' > '1.0.0')."""
    vs = {n.version for n in notes}
    return max(vs, key=lambda v: _vkey('Version_' + v)) if vs else None


def ordered_versions(notes) -> list:
    return sorted({n.version for n in notes}, key=lambda v: _vkey('Version_' + v), reverse=True)


class _Parser(HTMLParser):
    """h1 / h2 / h3 headings and li bullets of the article (nested bullets keep their parent)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.section, self.h2 = '', '', ''
        self.items = []            # (section, text, parent)
        self._tag = None
        self._buf = []
        self._li_stack = []        # text of open <li> (for nesting)
        self._done = False

    def handle_starttag(self, tag, attrs):
        if self._done:
            return
        if tag in ('h5', 'footer') and self.title:      # site footer (Sites / News / ...): the article is over
            self._flush_li()
            self._done = True
            return
        if tag in ('h1', 'h2', 'h3'):
            self._flush_li()
            self._tag, self._buf = tag, []
        elif tag == 'li':
            self._flush_li()
            self._li_stack.append({'buf': [], 'text': ''})
        elif tag in ('ul', 'ol') and self._li_stack:
            self._flush_li()

    def handle_endtag(self, tag):
        if self._done:
            return
        if tag in ('h1', 'h2', 'h3') and self._tag == tag:
            text = _clean(''.join(self._buf))
            self._tag = None
            if tag == 'h1':
                self.title = text
                self.h2 = ''
            elif tag == 'h2' and text:
                self.h2 = text
                if text.lower() in ('sites', 'news', 'about site', 'community'):
                    self._done = True
                    return
                self.section = text
            elif text:                             # h3: '<h2 part> · <h3>'
                if text.lower() in ('sites', 'news', 'about site', 'community'):
                    self._done = True
                    return
                self.section = f'{self.h2} · {text}' if self.h2 else text
        elif tag == 'li' and self._li_stack:
            self._flush_li()
            self._li_stack.pop()

    def _flush_li(self):
        if not self._li_stack:
            return
        cur = self._li_stack[-1]
        text = _clean(''.join(cur['buf']))
        cur['buf'] = []
        if text and self.title:
            cur['text'] = (cur['text'] + ' ' + text).strip()
            parent = next((o['text'] for o in reversed(self._li_stack[:-1]) if o['text']), '')
            self.items.append((self.section, text, parent))

    def handle_data(self, data):
        if self._done:
            return
        if self._tag:
            self._buf.append(data)
        elif self._li_stack:
            self._li_stack[-1]['buf'].append(data)


def _clean(s):
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()


def parse(page_html: str, version: str, url: str = '') -> list:
    p = _Parser()
    p.feed(page_html)
    p._flush_li()
    out, seen = [], set()
    for section, text, parent in p.items:
        key = (section, text)
        if key in seen:
            continue
        seen.add(key)
        out.append(Note(version, p.title, section, text, parent, url))
    return out


def versions_from_index(index_html: str) -> list:
    """['Version_1.0.0B', 'Version_1.0.0'] newest first (as linked from poe2db's front page)."""
    found = []
    for m in re.finditer(r'href="/us/(Version_[0-9A-Za-z._-]+)"', index_html):
        if m.group(1) not in found:
            found.append(m.group(1))
    return sorted(found, key=_vkey, reverse=True)


def _vkey(slug):
    m = re.match(r'Version_(\d+)\.(\d+)\.(\d+)([A-Za-z]?)', slug)
    if not m:
        return (0, 0, 0, '')
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4).lower())


def label(slug):
    m = re.match(r'Version_(.+)', slug)
    v = m.group(1) if m else slug
    return v[:-1] + v[-1].lower() if v and v[-1].isalpha() else v


# ------------------------------------------------------------------ fetching + cache

def _cache_dir() -> Path:
    p = paths.user_dir() / 'patchnotes'
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get(url, timeout=15) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(8_000_000).decode('utf-8', 'replace')


def fetch(limit=4, get=_get) -> list:
    """Button press: the newest `limit` versions from poe2db (network). Returns [Note] newest first and caches."""
    slugs = versions_from_index(get(INDEX))[:limit]
    if not slugs:
        raise RuntimeError('poe2db 첫 페이지에서 패치 버전 링크를 못 찾았어요 (사이트가 바뀌었을 수 있어요). 전에 받은 자료를 그대로 둘게요.')
    notes, pages = [], {}
    for slug in slugs:
        url = f'{BASE}/us/{slug}'
        page = get(url)
        got = parse(page, label(slug), f'{BASE}/kr/{slug}')
        if not got:
            raise RuntimeError(f'{label(slug)} 페이지에서 패치 내용을 한 줄도 못 읽었어요. 전에 받은 자료를 그대로 둘게요.')
        pages[slug] = page
        notes += got
    for slug, page in pages.items():            # only now, after every page parsed fine
        (_cache_dir() / f'{slug}.html').write_text(page, encoding='utf-8')
    (_cache_dir() / 'index.json').write_text(json.dumps({'versions': slugs, 'fetched': int(time.time())}),
                                             encoding='utf-8')
    return notes


def cached() -> tuple:
    """(notes, fetched time) from the last button press, no network."""
    try:
        idx = json.loads((_cache_dir() / 'index.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return [], None
    notes = []
    for slug in idx.get('versions', []):
        try:
            page = (_cache_dir() / f'{slug}.html').read_text(encoding='utf-8')
        except OSError:
            continue
        notes += parse(page, label(slug), f'{BASE}/kr/{slug}')
    return notes, idx.get('fetched')


# ------------------------------------------------------------------ what a build uses

def _ko_lookup():
    try:
        d = datastore.load('ko_names.json')
    except (OSError, ValueError):
        return {}
    out = {}
    for group in ('gems', 'uniques'):
        for ko, en in (d.get(group) or {}).items():
            out.setdefault(en.lower(), ko)
    return out


def _triggers() -> dict:
    try:
        return datastore.load('skill_triggers.json').get('triggers') or {}
    except (OSError, ValueError):
        return {}


def build_terms(summary, tree=None, raw_classes=()) -> list:
    """[(kind, English name, Korean label)] the build uses: skills, supports, skills they trigger, uniques,
    ascendancy, class, allocated keystones / notables."""
    ko = _ko_lookup()
    terms = []

    def add(kind, en):
        en = (en or '').strip()
        if len(en) < 4 or any(t[1].lower() == en.lower() for t in terms):
            return
        terms.append((kind, en, ko.get(en.lower()) or datastore.en_to_ko_names().get(en, en)))
    trig = _triggers()
    for g in getattr(summary, 'groups', []) or []:
        for gem in g.gems:
            name = re.sub(r'\s+Support$', '', gem.name or '')
            add('보조 젬' if gem.support else '스킬', name)
    for g in getattr(summary, 'groups', []) or []:
        for gem in g.gems:
            if not gem.support:
                for t in trig.get(gem.name or '', ()):         # Ice-Tipped Arrows -> Ice Fragments (1.0.1 fix)
                    add('발동 스킬', t)
    for it in (getattr(summary, 'items', {}) or {}).values():
        lines = [x.strip() for x in (it.text or '').splitlines() if x.strip()]
        if any(x.lower() == 'rarity: unique' for x in lines):
            i = next(i for i, x in enumerate(lines) if x.lower() == 'rarity: unique')
            if i + 1 < len(lines):
                add('고유', lines[i + 1])
    add('전직', getattr(summary, 'ascendancy', ''))
    add('직업', getattr(summary, 'class_name', ''))
    if tree is not None:
        for k in list(getattr(summary, 'nodes', []) or []):
            n = tree.nodes.get(str(k))
            if n is not None and (n.keystone or n.notable) and n.name:
                add('핵심 노드' if n.keystone else '특출 노드', n.name)
    return terms


def class_terms(class_name, ascendancy=None, raw_classes=()) -> list:
    """Terms for another class / ascendancy (filter for builds that are not loaded)."""
    terms = [('직업', class_name, class_name)]
    for c in raw_classes or ():
        if c.get('name') == class_name:
            for a in c.get('ascendancies', []) or []:
                name = a.get('name')
                if name and (ascendancy in (None, '', name)):
                    terms.append(('전직', name, name))
    return terms


def all_ascendancies(raw_classes) -> set:
    return {a.get('name') for c in raw_classes or () for a in (c.get('ascendancies') or []) if a and a.get('name')}


def other_ascendancy(note, mine, every) -> bool:
    """The line sits under another ascendancy's heading (e.g. Ice Shot under Gemling Legionnaire for a Deadeye)."""
    sec = note.section
    return any(a and a != mine and a in sec for a in every) and not (mine and mine in sec)


def _pattern(term):
    """Whole words, any case. A one-word gem name that is also an ordinary word (Pierce, Chain, Fork...) must be
    written like a gem: capitalised and followed by ':' / ' Support' / ' gem', or start the line."""
    kind, en = term[0], term[1]
    word = re.escape(en)
    if kind in ('스킬', '보조 젬') and ' ' not in en:
        return re.compile(r'(?:^|[\s(])' + word + r'(?=:|\s+Support\b|\s+(?:Skill\s+)?[Gg]em\b)|^' + word + r'\b')
    return re.compile(r'(?<![A-Za-z])' + word + r'(?![A-Za-z])', re.I)


def match(notes, terms) -> list:
    """Notes that mention a term (whole words, any case). Each returned note has .hits filled."""
    pats = [(t, _pattern(t)) for t in terms]
    out = []
    for n in notes:
        hits = [t for t, p in pats if any(p.search(x) for x in (n.section, n.parent, n.text) if x)]
        if hits:
            n.hits = hits
            out.append(n)
    return out
