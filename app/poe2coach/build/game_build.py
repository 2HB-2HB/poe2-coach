"""Read the game's Build Planner files (*.build, GGG format v1) and turn them into PoB2 builds.

Sites such as Mobalytics offer these files ("Build Planner Export"). One file is one stage of a guide:
passives (tree node ids), skills with supports (gem metadata ids, with level ranges) and gear notes
("Base\\n1. mod\\n2. mod", with level ranges). We build a PoB2 XML from them so the app can calculate:
  * passives -> the PoB2 1.0 tree spec (weapon-set passives kept),
  * skills -> socket groups (first skill = main skill),
  * gear notes -> rare items with exactly the listed mods (no implicits; rolls as written).
Everything else (charms' charges, flask details) is approximate and marked as such in the UI.
Format: https://www.pathofexile.com/developer/docs/game#buildplanner
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .. import datastore

SLOT = {'Weapon1': 'Weapon 1', 'Offhand1': 'Weapon 2', 'Weapon2': 'Weapon 1 Swap', 'Offhand2': 'Weapon 2 Swap',
        'Helm1': 'Helmet', 'BodyArmour1': 'Body Armour', 'Gloves1': 'Gloves', 'Boots1': 'Boots',
        'Amulet1': 'Amulet', 'Belt1': 'Belt', 'Ring1': 'Ring 1', 'Ring2': 'Ring 2', 'Ring3': 'Ring 3'}
MAX_BYTES = 2_000_000


@dataclass
class GameBuild:
    name: str
    author: str
    link: str
    ascendancy: str
    passives: list                      # [(node ident, weapon_set or None, additional_text)]
    skills: list                        # [{'id', 'level_interval', 'supports': [ids], 'text'}]
    gear: list                          # [{'slot', 'level_interval', 'base', 'mods': [..], 'text'}]
    source: str = ''
    level_range: tuple = (1, 100)
    notes: list = field(default_factory=list)
    passive_ranges: dict = field(default_factory=dict)   # node ident -> (lo, hi) when the file gives level_interval

    @property
    def stage_title(self):
        a, b = self.level_range
        lv = f'{a}~{b}레벨' if b < 100 else f'{a}레벨+'
        return f'{lv} · {self.name}' if self.level_range != (1, 100) else self.name


def _range(v):
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, int) for x in v):
        return max(1, v[0]), min(100, v[1])
    return 1, 100


def level_range_from_name(text: str):
    """'lvl 22-30 - ...' -> (22, 30); '1-14act 1' -> (1, 14); 'lvl 60+' -> (60, 100); 'Early' -> None."""
    m = re.search(r'(\d{1,3})\s*[-~]\s*(\d{1,3})', text)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= b <= 100:
            return a, b
    m = re.search(r'(?:lvl|level|레벨)\s*(\d{1,3})\s*\+', text, re.I) or re.search(r'^\s*(\d{1,3})\s*\+', text)
    if m and 1 <= int(m.group(1)) <= 100:
        return int(m.group(1)), 100
    # 'lvl 75 Cluster Swap', 'lvl 90 Cluster traps': a starting level with no range or '+' (review 040d16a)
    m = re.search(r'(?:lvl|level|레벨)\s*(\d{1,3})(?![\d\s]*[-~+\d])', text, re.I)
    if m and 1 <= int(m.group(1)) <= 100:
        return int(m.group(1)), 100
    return None


def stage_rank(name: str) -> int:
    """Order for stage names without a level range: ACT 1..6 / campaign first, then starter, mid, endgame, late,
    uber, min-max / aspirational (Scorpius, Fubgun gas arrow, Waggle exports)."""
    t = (name or '').lower()
    for words, rank in ((('aspirational', 'minmax', 'min max', 'min-max'), 70), (('uber',), 65), (('late',), 60),
                        (('endgame', 'end game', 'maps', 'mapping'), 50), (('mid',), 40),
                        (('starter', 'early', 'start'), 30), (('campaign', 'leveling', 'levelling'), 5)):
        if any(w in t for w in words):
            return rank
    m = re.search(r'\bact\s*(\d)', t)
    if m:
        return 10 + int(m.group(1))
    return 55


def sort_stages(gbs: list) -> list:
    return sorted(gbs, key=lambda g: (g.level_range == (1, 100), g.level_range, stage_rank(g.name), g.name))


def ascendancy_nodes(gb: 'GameBuild', tree) -> dict:
    """{node key: name} of the ascendancy passives this stage takes (tree raw 'ascendancyId')."""
    out = {}
    for pid, _ws, _t in gb.passives:
        key = tree.ident_to_key.get(pid)
        if key and (tree.raw.get(key) or {}).get('ascendancyId'):
            n = tree.nodes.get(key)
            out[key] = (n.ko or n.name) if n else key
    return out


def stage_needs(prev: 'GameBuild', nxt: 'GameBuild', tree) -> list:
    """Ascendancy passives the next stage has that the previous one doesn't (names). The game log and screen reads
    never tell which ascendancy nodes the character took, so a level-based stage switch must not assume them."""
    have = ascendancy_nodes(prev, tree)
    return [name for key, name in ascendancy_nodes(nxt, tree).items() if key not in have]


def parse(raw: bytes, source: str = '') -> GameBuild:
    if len(raw) > MAX_BYTES:
        raise ValueError('빌드 파일이 너무 커요.')
    try:
        d = json.loads(raw.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError('게임 빌드 플래너 파일(.build)이 아니에요.') from exc
    if not isinstance(d, dict) or not ('passives' in d or 'skills' in d):
        raise ValueError('게임 빌드 플래너 파일(.build) 형식이 아니에요.')
    # the official Build Planner format allows a plain id string or an object for passives, skills and supports
    # (review c597b02); entries of any other shape are counted and reported, never dropped silently
    passives, ranges, bad = [], {}, 0
    for p in d.get('passives') or []:
        if isinstance(p, str):
            passives.append((p, None, ''))
        elif isinstance(p, dict) and isinstance(p.get('id'), str):
            ws = p.get('weapon_set')
            passives.append((p['id'], ws if ws in (1, 2) else None, str(p.get('additional_text') or '')))
            if p.get('level_interval') is not None:
                ranges[p['id']] = _range(p.get('level_interval'))
        else:
            bad += 1
    skills = []
    for s in d.get('skills') or []:
        if isinstance(s, str):
            s = {'id': s}
        if not isinstance(s, dict) or not isinstance(s.get('id'), str):
            bad += 1
            continue
        sup, sup_rng = [], []
        for x in s.get('support_skills') or []:
            if isinstance(x, str):
                sup.append(x)
                sup_rng.append((1, 100))
            elif isinstance(x, dict) and isinstance(x.get('id'), str):
                sup.append(x['id'])
                sup_rng.append(_range(x.get('level_interval')) if x.get('level_interval') is not None else (1, 100))
            else:
                bad += 1
        skills.append({'id': s['id'], 'level_interval': _range(s.get('level_interval')), 'supports': sup,
                       'support_ranges': sup_rng, 'text': str(s.get('additional_text') or '')})
    gear = []
    for g in d.get('inventory_slots') or []:
        if not isinstance(g, dict):
            continue
        text = str(g.get('additional_text') or '').strip()
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        base = lines[0] if lines else ''
        mods = [re.sub(r'^\d+\s*[.)]\s*', '', ln) for ln in lines[1:]]
        gear.append({'slot': str(g.get('inventory_id') or ''), 'level_interval': _range(g.get('level_interval')),
                     'base': base, 'mods': mods, 'text': text})
    name = str(d.get('name') or Path(source).stem or '게임 빌드')
    rng = level_range_from_name(name) or level_range_from_name(Path(source).name) or (1, 100)
    gb = GameBuild(name, str(d.get('author') or ''), str(d.get('link') or ''), str(d.get('ascendancy') or ''),
                   passives, skills, gear, source, rng, passive_ranges=ranges)
    if bad:
        gb.notes.append(f'빌드 파일에서 읽지 못한 항목 {bad}개는 뺐어요 (형식이 달라요).')
    odd = _odd_intervals(d)
    if odd:
        gb.notes.append(f'레벨 구간 {odd}개는 해석하지 못해서 전체 레벨(1-100)로 봤어요 (예: 숫자 하나만 있음).')
    return gb


def _odd_intervals(d) -> int:
    """level_interval values that are present but not a [lo, hi] pair of whole numbers (review b106a8e)."""
    def odd(v):
        return v is not None and not (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, int) for x in v))
    n = 0
    for p in d.get('passives') or []:
        n += isinstance(p, dict) and odd(p.get('level_interval'))
    for s in d.get('skills') or []:
        if isinstance(s, dict):
            n += odd(s.get('level_interval'))
            n += sum(isinstance(x, dict) and odd(x.get('level_interval')) for x in s.get('support_skills') or [])
    for g in d.get('inventory_slots') or []:
        n += isinstance(g, dict) and odd(g.get('level_interval'))
    return n


def load(path: Path) -> GameBuild:
    return parse(Path(path).read_bytes(), str(path))


# ------------------------------------------------------------------ to PoB2 XML

def _norm_gem(gid: str) -> str:
    return gid.replace('Metadata/Items/Gems/', 'Metadata/Items/Gem/')


def _gem_table():
    out = {}
    for g in datastore.pob_items()['gems']:
        if g.get('gameId'):
            out.setdefault(_norm_gem(g['gameId']), g)
    return out


def gem_level(char_level: int) -> int:
    """Rough active-gem level for a character level (uncut gems you would have by then). Approximation."""
    return max(1, min(20, round(char_level / 4.5) + 1))


def _class_for(tree, gb: GameBuild, keys):
    raw_classes = tree.raw_classes
    if gb.ascendancy:
        for i, c in enumerate(raw_classes):
            for j, a in enumerate(c.get('ascendancies') or [], 1):
                if a.get('id') == gb.ascendancy:
                    return i, c.get('name', ''), j, a.get('name') or '', a.get('id')
    # no ascendancy: the class whose start node touches the passives
    for idx, start in tree.starts.items():
        if tree.adj.get(start, set()) & set(keys):
            return idx, raw_classes[idx].get('name', ''), 0, '', ''
    raise ValueError('빌드 파일에서 직업을 알아내지 못했어요.')


WEAPON_SET_NOTE = ('게임 빌드 파일에는 스킬이 어느 무기 세트에 붙는지 정보가 없어서 모든 스킬을 무기 세트 1로 계산했어요. '
                   '무기 세트 2로 쓰는 스킬은 내 빌드 탭 스킬 칸 오른쪽 "무기" 표시를 눌러 바꾸면 그 세트로 계산해요.')


def to_pob_xml(gb: GameBuild, tree, level: int | None = None) -> tuple:
    """-> (xml bytes, notes list). `tree` is passive.tree.Tree (official 1.0 export)."""
    lo, hi = gb.level_range
    level = level or (hi if hi < 100 else (min(90, lo + 10) if lo > 1 else 90))
    ident = tree.ident_to_key
    notes = []
    main, sets = [], {1: [], 2: []}
    unknown = 0
    late = 0
    for pid, ws, _t in gb.passives:
        lo_p, hi_p = gb.passive_ranges.get(pid, (1, 100))
        if not lo_p <= level <= hi_p:              # this passive belongs to another level window of the stage
            late += 1
            continue
        key = ident.get(pid)
        if not key:
            unknown += 1
            continue
        (sets[ws] if ws else main).append(key)
    if unknown:
        notes.append(f'1.0 트리에 없는 패시브 {unknown}개는 뺐어요.')
    if late:
        notes.append(f'레벨 {level}에 아직(또는 더 이상) 안 찍는 패시브 {late}개는 뺐어요 (파일의 레벨 구간).')
    notes = list(gb.notes) + notes
    cls_idx, cls_name, asc_idx, asc_name, asc_id = _class_for(tree, gb, main)
    root = ET.Element('PathOfBuilding2')
    ET.SubElement(root, 'Build', {'className': cls_name, 'ascendClassName': asc_name or 'None', 'level': str(level),
                                  'characterLevelAutoMode': 'false', 'mainSocketGroup': '1', 'targetVersion': '0_1',
                                  'viewMode': 'TREE'})
    tr = ET.SubElement(root, 'Tree', {'activeSpec': '1'})
    spec = ET.SubElement(tr, 'Spec', {'treeVersion': '1_0', 'classId': str(cls_idx), 'classInternalId': str(cls_idx),
                                      'ascendClassId': str(asc_idx), 'ascendancyInternalId': asc_id or '',
                                      'secondaryAscendClassId': 'nil', 'masteryEffects': '',
                                      'nodes': ','.join(dict.fromkeys(main + sets[1] + sets[2]))})
    for ws in (1, 2):
        if sets[ws]:
            ET.SubElement(spec, f'WeaponSet{ws}', {'nodes': ','.join(sets[ws])})
    # skills
    gems = _gem_table()
    sk = ET.SubElement(root, 'Skills', {'activeSkillSet': '1', 'defaultGemLevel': 'normalMaximum',
                                        'defaultGemQuality': '0', 'sortGemsByDPS': 'true'})
    sset = ET.SubElement(sk, 'SkillSet', {'id': '1', 'title': gb.name})
    missing_gems = 0
    for s in gb.skills:
        a, b = s['level_interval']
        enabled = a <= level <= b
        skill = ET.SubElement(sset, 'Skill', {'enabled': 'true' if enabled else 'false', 'slot': '', 'label': '',
                                              'mainActiveSkill': '1', 'includeInFullDPS': 'false'})
        rngs = [(1, 100)] + list(s.get('support_ranges') or [(1, 100)] * len(s['supports']))
        for i, gid in enumerate([s['id']] + s['supports']):
            if i and not rngs[i][0] <= level <= rngs[i][1]:   # support not used at this level yet / any more
                continue
            g = gems.get(_norm_gem(gid))
            if not g:
                missing_gems += 1
                continue
            lv = 1 if g.get('support') else gem_level(level)
            lv = min(lv, int(g.get('maxLevel') or 20))
            ET.SubElement(skill, 'Gem', {'nameSpec': g['name'], 'gemId': g['gameId'], 'variantId': g.get('variantId') or '',
                                         'skillId': g.get('grantedEffectId') or '', 'level': str(lv), 'quality': '0',
                                         'enabled': 'true', 'enableGlobal1': 'true', 'enableGlobal2': 'false',
                                         'count': '1'})
    if missing_gems:
        notes.append(f'PoB2가 모르는 젬 {missing_gems}개는 뺐어요.')
    if any(g.get('slot') in ('Weapon2', 'Offhand2') for g in gb.gear):     # a second weapon set is used
        # .build skills carry no weapon-set field (checked on real Fubgun exports), so every skill is put on set 1
        notes.append(WEAPON_SET_NOTE)
    # gear: per slot, the entry meant for this level (else the closest earlier one, else the first)
    items = ET.SubElement(root, 'Items', {'activeItemSet': '1', 'useSecondWeaponSet': 'false'})
    iset = ET.SubElement(items, 'ItemSet', {'id': '1', 'useSecondWeaponSet': 'false'})
    chosen, counters = {}, {'Flask': 0, 'Charm': 0}
    for g in gb.gear:
        slot = SLOT.get(g['slot'])
        if not slot:
            kind = 'Flask' if g['slot'].startswith('Flask') else ('Charm' if g['slot'].startswith('Charm') else None)
            if not kind:
                continue
            counters[kind] += 1
            slot = f'{kind} {counters[kind]}'
        chosen.setdefault(slot, []).append(g)
    base_names = {b['name'] for b in datastore.pob_items()['bases']}
    skipped = []
    item_id = 0
    for slot, cands in chosen.items():
        fit = [g for g in cands if g['level_interval'][0] <= level <= g['level_interval'][1]]
        early = sorted((g for g in cands if g['level_interval'][0] <= level), key=lambda g: -g['level_interval'][0])
        g = (fit or early or cands)[0]
        if not g['base']:
            continue
        if g['base'] not in base_names:
            skipped.append(g['base'] or slot)
            continue
        item_id += 1
        text = '\n'.join(['Rarity: RARE', g['base'], g['base'], 'Item Level: 82', 'Quality: 0',
                          'Implicits: 0'] + g['mods'])
        ET.SubElement(items, 'Item', {'id': str(item_id)}).text = text
        ET.SubElement(iset, 'Slot', {'name': slot, 'itemId': str(item_id)})
        if g['level_interval'][0] > level:
            notes.append(f'{slot}: 이 단계 레벨보다 늦게 쓰는 장비({g["level_interval"][0]}레벨~)로 계산했어요.')
    if skipped:
        notes.append('PoB2가 모르는 장비 베이스는 뺐어요: ' + ', '.join(skipped[:4]))
    cfg = ET.SubElement(root, 'Config', {'activeConfigSet': '1'})
    ET.SubElement(cfg, 'ConfigSet', {'id': '1', 'title': 'Default'})
    notes.insert(0, f'장비는 가이드에 적힌 옵션만 넣은 희귀 아이템이에요 (고정 옵션 없음). 젬 레벨은 캐릭터 레벨 {level} 기준 '
                    f'대략 {gem_level(level)}로 계산했어요.')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True), notes


def guide_from(builds: list):
    """Level tips from one or more .build files (gear notes, skills, passive notes), for the level-guide tab."""
    from ..guides import Guide, Tip
    tips = []
    slot_ko = {'Weapon1': '무기', 'Weapon2': '무기 세트 2', 'Offhand2': '보조 무기 세트 2', 'Offhand1': '보조 무기', 'Helm1': '투구', 'BodyArmour1': '갑옷', 'Gloves1': '장갑',
               'Boots1': '신발', 'Amulet1': '목걸이', 'Belt1': '허리띠', 'Ring1': '반지', 'Ring2': '반지',
               'Flask1': '플라스크', 'Charm1': '호신부'}
    gems = _gem_table()

    def gname(gid):
        g = gems.get(_norm_gem(gid))
        return datastore.ko_name(g['name']) if g else gid.rsplit('/', 1)[-1].replace('SkillGem', '').replace('SupportGem', '')

    def gen(gid):
        g = gems.get(_norm_gem(gid))
        return g['name'] if g else ''
    merged = {}                       # (kind, text) -> [min, max, when, gems, item]

    def add(kind, text, a, b, when, gem_en=(), item=''):
        k = (kind, text)
        if k in merged:
            merged[k][0] = min(merged[k][0], a)
            merged[k][1] = max(merged[k][1], b)
        else:
            merged[k] = [a, b, when, tuple(x for x in gem_en if x), item]
    for gb in builds:
        lo, hi = gb.level_range
        for s in gb.skills:
            a, b = s['level_interval']
            text = f'{gname(s["id"])}' + (' + ' + ', '.join(gname(x) for x in s['supports']) if s['supports'] else '')
            if s['text']:
                text += f' — {s["text"]}'
            # shown while this stage lasts (the file is one stage of the guide)
            add('젬', text, max(a, lo), max(max(a, lo), hi), f'{a}레벨~',
                [gen(s['id'])] + [gen(x) for x in s['supports']])
        for g in gb.gear:
            if not g['text']:
                continue
            a, b = g['level_interval']
            mods = ' / '.join(_ko_mod(m) for m in g['mods'])
            text = f'{slot_ko.get(g["slot"], g["slot"])}: {datastore.ko_name(g["base"])}' + (f' — {mods}' if mods else '')
            add('장비', text, max(a, lo), max(max(a, lo), hi), f'{a}레벨~', item=g['base'])
        for pid, _ws, t in gb.passives:
            if t:
                add('패시브', t, lo, hi, '')
    for (kind, text), (a, b, when, gem_en, item) in merged.items():
        tips.append(Tip(a, b, kind, text, when, gem_en, item))
    tips.sort(key=lambda t: (t.min, t.kind))
    first = builds[0] if builds else None
    return Guide('gamebuild:' + (first.name if first else ''), f'빌드 파일: {first.author if first else ""} '
                 f'({len(builds)}단계)', tips, first.author if first else '', first.link if first else '', '1.0',
                 '불러온 게임 빌드 파일(.build)에 적힌 장비·젬 추천을 레벨별로 보여줘요. 단계가 바뀌는 레벨에 맞춰 나와요.',
                 builtin=True)


def _ko_mod(line):
    from ..craft import moddb
    return moddb.ko_line(line)
