"""PoB2 build codes and build XML: decode, read a summary, and make edited copies.

Edited copies (gem swap, extra support, level change) are sent to the PoB2 engine
to compare against the original. Nothing here talks to the game.
"""
from __future__ import annotations

import base64
import binascii
import copy
import re
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field

MAX_XML = 8 * 1024 * 1024

SLOT_KO = {
    'Weapon 1': '무기', 'Weapon 2': '보조 무기(화살통·방패)', 'Helmet': '투구', 'Body Armour': '갑옷',
    'Gloves': '장갑', 'Boots': '신발', 'Amulet': '목걸이', 'Ring 1': '반지 1', 'Ring 2': '반지 2',
    'Ring 3': '반지 3', 'Belt': '허리띠', 'Flask 1': '생명력 플라스크', 'Flask 2': '마나 플라스크',
    'Charm 1': '호신부 1', 'Charm 2': '호신부 2', 'Charm 3': '호신부 3',
    'Weapon 1 Swap': '무기(세트 2)', 'Weapon 2 Swap': '보조 무기(세트 2)',
}


def decode(value: str) -> bytes:
    """Build code (or pasted XML) -> XML bytes. Rejects links, DTDs and oversized data."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError('PoB2 빌드 코드(또는 XML)를 붙여 넣으세요.')
    value = value.strip().lstrip('﻿')
    if value.startswith('<'):
        raw = value.encode('utf-8')
    else:
        if re.match(r'^https?://', value):
            raise ValueError('링크 말고 PoB2의 "내보내기 → 코드 복사"로 얻은 코드를 넣으세요.')
        value = ''.join(value.split())
        if not re.fullmatch(r'[A-Za-z0-9_\-+/]+={0,2}', value):
            raise ValueError('PoB2 빌드 코드 형식이 아니에요.')
        try:
            value = value.replace('+', '-').replace('/', '_').rstrip('=')
            packed = base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
            dz = zlib.decompressobj()
            raw = dz.decompress(packed, MAX_XML + 1)
            if not dz.eof:
                raise ValueError('빌드 코드가 잘렸어요. 전체를 다시 복사하세요.')
        except (binascii.Error, zlib.error) as exc:
            raise ValueError('PoB2 빌드 코드를 열 수 없어요. 전체를 다시 복사하세요.') from exc
    if len(raw) > MAX_XML or b'\x00' in raw or re.search(br'<!DOCTYPE|<!ENTITY', raw, re.I):
        raise ValueError('크기 제한을 넘었거나 허용하지 않는 형식의 빌드예요.')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError('PoB2 빌드 XML을 읽지 못했어요.') from exc
    if root.tag not in ('PathOfBuilding', 'PathOfBuilding2') or root.find('Build') is None:
        raise ValueError('PoB2 빌드가 아니에요.')
    if root.tag == 'PathOfBuilding':
        root.tag = 'PathOfBuilding2'
        raw = ET.tostring(root, encoding='utf-8')
    return raw


def encode(xml: bytes) -> str:
    return base64.urlsafe_b64encode(zlib.compress(xml, 9)).decode('ascii')


@dataclass
class Gem:
    name: str
    gem_id: str
    level: int
    quality: int
    enabled: bool
    support: bool
    index: int


@dataclass
class SkillGroup:
    index: int              # 1-based, same as PoB's socket group number
    label: str
    enabled: bool
    gems: list
    slot: str = ''
    weapon_set: int | None = None   # 1 / 2 = only with that weapon set (PoB2 set1/set2), None = both

    @property
    def title(self):
        actives = [g.name for g in self.gems if not g.support and g.enabled]
        return actives[0] if actives else (self.label or (self.gems[0].name if self.gems else '빈 그룹'))


@dataclass
class EquippedItem:
    slot: str
    item_id: str
    text: str


@dataclass
class BuildSummary:
    class_name: str
    ascendancy: str
    level: int
    main_group: int
    tree_version: str
    nodes: list
    weapon_nodes: list
    groups: list = field(default_factory=list)
    items: dict = field(default_factory=dict)        # slot -> EquippedItem
    stats: dict = field(default_factory=dict)        # PlayerStat values saved in the file
    jewels: dict = field(default_factory=dict)       # tree jewel socket node id -> EquippedItem (active spec)
    weapon_sets: dict = field(default_factory=dict)  # '1' / '2' -> node ids taken for that weapon set only

    @property
    def main_skill(self):
        for g in self.groups:
            if g.index == self.main_group:
                return g.title
        return '미확인'


def _int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _active_skill_set(skills):
    if skills is None:
        return []
    sets = skills.findall('SkillSet')
    if not sets:
        return skills.findall('Skill')
    active = skills.get('activeSkillSet', '1')
    for s in sets:
        if s.get('id') == active:
            return s.findall('Skill')
    return sets[0].findall('Skill')


def _active_spec(tree):
    if tree is None:
        return None
    specs = tree.findall('Spec')
    if not specs:
        return None
    index = _int(tree.get('activeSpec'), 1)
    return specs[index - 1] if 1 <= index <= len(specs) else specs[-1]


def stages(xml: bytes) -> dict:
    """Guide builds keep several stages: passive specs, item sets and skill sets (e.g. 'Levels 1 to 14').

    Returns {'specs': [(index, title)], 'items': [(id, title)], 'skills': [(id, title)],
             'active': (spec_index, item_set_id, skill_set_id)}.
    """
    root = ET.fromstring(xml)
    tree, items, skills = root.find('Tree'), root.find('Items'), root.find('Skills')
    specs = [(i, sp.get('title') or f'트리 {i}') for i, sp in enumerate(tree.findall('Spec') if tree is not None else [], 1)]
    isets = [(st.get('id'), st.get('title') or f'장비 {st.get("id")}') for st in
             (items.findall('ItemSet') if items is not None else [])]
    ssets = [(st.get('id'), st.get('title') or f'스킬 {st.get("id")}') for st in
             (skills.findall('SkillSet') if skills is not None else [])]
    active = (_int(tree.get('activeSpec'), 1) if tree is not None else 1,
              items.get('activeItemSet', '1') if items is not None else '1',
              skills.get('activeSkillSet', '1') if skills is not None else '1')
    return {'specs': specs, 'items': isets, 'skills': ssets, 'active': active}


def _stage_key(title):
    m = re.match(r'\s*(\d+)', title or '')
    return m.group(1) if m else (title or '').strip().casefold()


def matching_sets(xml: bytes, spec_index: int):
    """Item set and skill set that belong with a passive spec (same leading number or title, else same position)."""
    st = stages(xml)
    title = dict(st['specs']).get(spec_index, '')
    key = _stage_key(title)

    def pick(rows):
        for sid, t in rows:
            if _stage_key(t) == key:
                return sid
        return rows[spec_index - 1][0] if 0 < spec_index <= len(rows) else None
    return pick(st['items']), pick(st['skills'])


def with_stage(xml: bytes, spec_index: int | None = None, item_set: str | None = None,
               skill_set: str | None = None) -> bytes:
    """Copy of the build with another stage made active (what PoB's set dropdowns do)."""
    root = ET.fromstring(xml)
    if spec_index is not None and root.find('Tree') is not None:
        root.find('Tree').set('activeSpec', str(spec_index))
    if item_set is not None and root.find('Items') is not None:
        root.find('Items').set('activeItemSet', str(item_set))
    if skill_set is not None and root.find('Skills') is not None:
        root.find('Skills').set('activeSkillSet', str(skill_set))
    return ET.tostring(root, encoding='utf-8')


def summary(xml: bytes) -> BuildSummary:
    root = ET.fromstring(xml)
    b = root.find('Build')
    spec = _active_spec(root.find('Tree'))
    nodes = [n for n in (spec.get('nodes', '') if spec is not None else '').split(',') if n.strip()]
    weapon_nodes = []
    weapon_sets = {}
    if spec is not None:
        for ws in list(spec):
            if ws.tag.startswith('WeaponSet'):
                ids = [n for n in ws.get('nodes', '').split(',') if n.strip()]
                weapon_nodes += ids
                weapon_sets[ws.tag[len('WeaponSet'):]] = ids
    groups = []
    for gi, skill in enumerate(_active_skill_set(root.find('Skills')), 1):
        gems = []
        for ii, gem in enumerate(skill.findall('Gem'), 1):
            gid = gem.get('gemId', '') or ''
            gems.append(Gem(gem.get('nameSpec') or gid.split('/')[-1], gid, _int(gem.get('level'), 1),
                            _int(gem.get('quality'), 0), gem.get('enabled', 'true') != 'false',
                            'SupportGem' in gid or gem.get('skillId', '').startswith('Support'), ii))
        groups.append(SkillGroup(gi, skill.get('label', '') or '', skill.get('enabled', 'true') == 'true',
                                 gems, skill.get('slot', '') or '', skill_weapon_set(skill)))
    items = {}
    items_node = root.find('Items')
    if items_node is not None:
        by_id = {it.get('id'): (it.text or '').strip() for it in items_node.findall('Item')}
        sets = items_node.findall('ItemSet')
        active = items_node.get('activeItemSet', '1')
        chosen = next((s for s in sets if s.get('id') == active), sets[0] if sets else items_node)
        for slot in chosen.findall('Slot'):
            iid = slot.get('itemId', '0')
            if iid != '0' and iid in by_id:
                items[slot.get('name')] = EquippedItem(slot.get('name'), iid, _clean_item_text(by_id[iid]))
    jewels = {}
    if items_node is not None and spec is not None:
        for so in spec.iter('Socket'):
            iid, nid = so.get('itemId', '0'), so.get('nodeId', '')
            if iid != '0' and nid and iid in by_id:
                jewels[nid] = EquippedItem(f'Jewel {nid}', iid, _clean_item_text(by_id[iid]))
    stats = {}
    for ps in b.findall('PlayerStat'):
        try:
            stats[ps.get('stat')] = float(ps.get('value'))
        except (TypeError, ValueError):
            pass
    return BuildSummary(
        class_name=b.get('className', ''), ascendancy=b.get('ascendClassName', '') or '',
        level=_int(b.get('level'), 1), main_group=_int(b.get('mainSocketGroup'), 1),
        tree_version=spec.get('treeVersion', '') if spec is not None else '',
        nodes=nodes, weapon_nodes=weapon_nodes, groups=groups, items=items, stats=stats, jewels=jewels,
        weapon_sets=weapon_sets)


def skill_weapon_set(skill) -> int | None:
    """PoB2 Skill set1/set2: a missing attribute counts as 'on' (SkillsTab.LoadSkill / GetSocketGroupWeaponSet)."""
    on = {i: skill.get(f'set{i}') != 'false' for i in (1, 2)}
    if on[1] and not on[2]:
        return 1
    if on[2] and not on[1]:
        return 2
    return None


def _skill_keys(skills) -> list:
    """A key per skill of the active skill set that names the skill itself, not its place in the list (review
    9e3e310): the main active gem's id (else its name), the socket slot, and which one it is when the same gem sits
    in the same slot twice. 'g:<gem>|<slot>|<n>'; a group with no active gem gets ''."""
    out, seen = [], {}
    for skill in skills:
        act = next((g for g in skill.findall('Gem') if g.get('enabled', 'true') != 'false'
                    and 'SupportGem' not in (g.get('gemId') or '')
                    and not (g.get('skillId') or '').startswith('Support')), None)
        if act is None:
            out.append('')
            continue
        gem = act.get('gemId') or act.get('skillId') or act.get('nameSpec') or ''
        base = f"g:{gem}|{skill.get('slot', '') or ''}"
        seen[base] = seen.get(base, 0) + 1
        out.append(f'{base}|{seen[base]}')
    return out


def skill_keys(xml: bytes) -> dict:
    """{group index (1-based, active skill set): stable skill key} (see _skill_keys)."""
    root = ET.fromstring(xml)
    return {gi: k for gi, k in enumerate(_skill_keys(_active_skill_set(root.find('Skills'))), 1) if k}


def with_skill_sets(xml: bytes, choices: dict) -> bytes:
    """choices = {stable skill key (skill_keys): 1 | 2 | None}. 1/2 = that skill is used with that weapon set only
    (PoB2 then calculates it with that set's weapons and weapon-set passives); None = leave the build's own setting.
    A key that no skill of this xml has is not applied (another build / stage never takes it over)."""
    if not choices:
        return xml
    root = ET.fromstring(xml)
    skills = _active_skill_set(root.find('Skills'))
    for key, skill in zip(_skill_keys(skills), skills):
        ws = choices.get(key) if key else None
        if ws in (1, 2):
            skill.set('set1', 'true' if ws == 1 else 'false')
            skill.set('set2', 'true' if ws == 2 else 'false')
            skill.set('set3', 'false')
    return ET.tostring(root, encoding='utf-8')


def _clean_item_text(text):
    """PoB stores extra lines (Unique ID, Prefix: ..., LevelReq) inside item text; drop the noise."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if re.match(r'^(Unique ID|Prefix|Suffix|Selected Variant|Has Alt Variant|League|Catalyst\w*|ModRange)\s*:', s):
            continue
        out.append(s)
    return '\n'.join(out)


# ------------------------------------------------------------------ edited copies

def _skill_nodes(root):
    return _active_skill_set(root.find('Skills'))


def with_gem(xml: bytes, group: int, index: int | None, gem: dict, level: int, quality: int = 0) -> bytes:
    """Replace gem #index of group (1-based) with `gem`, or append it when index is None.

    `gem` is an entry from pob_items.json ('gems'): needs gameId, variantId, name.
    """
    root = ET.fromstring(xml)
    skills = _skill_nodes(root)
    if not 1 <= group <= len(skills):
        raise ValueError('스킬 그룹 번호가 빌드에 없어요.')
    skill = skills[group - 1]
    attrs = {'nameSpec': gem['name'], 'gemId': gem['gameId'], 'variantId': gem.get('variantId') or '',
             'skillId': gem.get('grantedEffectId') or '', 'level': str(level), 'quality': str(quality),
             'enabled': 'true', 'enableGlobal1': 'true', 'enableGlobal2': 'false', 'count': '1'}
    attrs = {k: v for k, v in attrs.items() if v != ''}
    gems = skill.findall('Gem')
    if index is None:
        ET.SubElement(skill, 'Gem', attrs)
    else:
        if not 1 <= index <= len(gems):
            raise ValueError('젬 위치가 그룹에 없어요.')
        target = gems[index - 1]
        for k in list(target.attrib):
            if k not in ('enableGlobal1', 'enableGlobal2', 'count'):
                del target.attrib[k]
        for child in list(target):
            target.remove(child)
        target.attrib.update(attrs)
    return ET.tostring(root, encoding='utf-8')


def remove_gem(xml: bytes, group: int, index: int) -> bytes:
    """Take gem #index (1-based) out of the group (the socket becomes empty)."""
    root = ET.fromstring(xml)
    skill = _skill_nodes(root)[group - 1]
    gems = skill.findall('Gem')
    if not 1 <= index <= len(gems):
        raise ValueError('젬 위치가 그룹에 없어요.')
    skill.remove(gems[index - 1])
    return ET.tostring(root, encoding='utf-8')


def without_gem(xml: bytes, group: int, index: int) -> bytes:
    root = ET.fromstring(xml)
    skills = _skill_nodes(root)
    gems = skills[group - 1].findall('Gem')
    gems[index - 1].set('enabled', 'false')
    return ET.tostring(root, encoding='utf-8')


def with_groups(xml: bytes, enabled_groups) -> bytes:
    """Only these socket groups (1-based, active skill set) enabled; the rest switched off (button checks)."""
    root = ET.fromstring(xml)
    keep = {int(i) for i in enabled_groups}
    for gi, skill in enumerate(_active_skill_set(root.find('Skills')), 1):
        skill.set('enabled', 'true' if gi in keep else 'false')
    return ET.tostring(root, encoding='utf-8')


def with_level(xml: bytes, level: int) -> bytes:
    root = ET.fromstring(xml)
    b = root.find('Build')
    b.set('level', str(level))
    b.set('characterLevelAutoMode', 'false')
    return ET.tostring(root, encoding='utf-8')


def with_nodes(xml: bytes, extra_nodes) -> bytes:
    """Add passive node ids to the active spec (for 'what does this notable give me')."""
    root = ET.fromstring(xml)
    spec = _active_spec(root.find('Tree'))
    if spec is None:
        raise ValueError('빌드에 패시브 트리가 없어요.')
    nodes = [n for n in spec.get('nodes', '').split(',') if n.strip()]
    for n in extra_nodes:
        if str(n) not in nodes:
            nodes.append(str(n))
    spec.set('nodes', ','.join(nodes))
    return ET.tostring(root, encoding='utf-8')


def with_node_set(xml: bytes, nodes, sets=None) -> bytes:
    """Replace the active spec's allocated nodes (e.g. with the tree read from the game screen).
    sets = {'1': ids, '2': ids}: my own weapon-set split, written as PoB2's WeaponSet1/2 (every node stays in
    'nodes'; the WeaponSetN list marks the ones that count only with that set). None = not split: the build's
    own WeaponSet lists are kept as they are."""
    root = ET.fromstring(xml)
    spec = _active_spec(root.find('Tree'))
    if spec is None:
        raise ValueError('빌드에 패시브 트리가 없어요.')
    ids = [str(n) for n in nodes]
    spec.set('nodes', ','.join(ids))
    if sets is not None:
        have = set(ids)
        for el in [x for x in list(spec) if x.tag.startswith('WeaponSet')]:
            spec.remove(el)
        for ws in ('1', '2'):
            part = sorted((str(n) for n in sets.get(ws, ()) if str(n) in have), key=lambda v: int(v) if v.isdigit() else 0)
            if part:
                el = ET.Element(f'WeaponSet{ws}', {'nodes': ','.join(part)})
                spec.insert(0, el)
    return ET.tostring(root, encoding='utf-8')


def without_items(xml: bytes, slots) -> bytes:
    """The build with these slots of the active item set emptied (the items stay in the list, unequipped)."""
    root = ET.fromstring(xml)
    items = root.find('Items')
    if items is None:
        return xml
    active = items.get('activeItemSet', '1')
    sets = items.findall('ItemSet')
    iset = next((x for x in sets if x.get('id') == active), sets[0] if sets else None)
    if iset is None:
        return xml
    for el in iset.findall('Slot'):
        if el.get('name') in set(slots):
            el.set('itemId', '0')
    return ET.tostring(root, encoding='utf-8')


def with_items(xml: bytes, slot_items: dict) -> bytes:
    """Put items (PoB item text, e.g. from the player's own copied gear) into the active item set's slots."""
    root = ET.fromstring(xml)
    items = root.find('Items')
    if items is None:
        items = ET.SubElement(root, 'Items', {'activeItemSet': '1', 'useSecondWeaponSet': 'false'})
    sets = items.findall('ItemSet')
    active = items.get('activeItemSet', '1')
    iset = next((s for s in sets if s.get('id') == active), sets[0] if sets else None)
    if iset is None:
        iset = ET.SubElement(items, 'ItemSet', {'id': '1', 'useSecondWeaponSet': 'false'})
        items.set('activeItemSet', '1')
    ids = [_int(it.get('id')) for it in items.findall('Item')]
    nxt = max(ids or [0]) + 1
    for slot, text in slot_items.items():
        el = ET.Element('Item', {'id': str(nxt)})
        el.text = '\n' + text.strip() + '\n'
        items.insert(len(items.findall('Item')), el)
        found = next((s for s in iset.findall('Slot') if s.get('name') == slot), None)
        if found is None:
            found = ET.SubElement(iset, 'Slot', {'name': slot})
        found.set('itemId', str(nxt))
        nxt += 1
    return ET.tostring(root, encoding='utf-8')


def with_jewels(xml: bytes, socket_items: dict) -> bytes:
    """Put jewels (PoB item text) into passive-tree jewel sockets of the active spec: {node id: text}.
    A socket the build already fills gets my jewel instead (2.7.3, user "쥬얼도 등록하게끔")."""
    if not socket_items:
        return xml
    root = ET.fromstring(xml)
    spec = _active_spec(root.find('Tree'))
    if spec is None:
        return xml
    items = root.find('Items')
    if items is None:
        items = ET.SubElement(root, 'Items', {'activeItemSet': '1', 'useSecondWeaponSet': 'false'})
    socks = spec.find('Sockets')
    if socks is None:
        socks = ET.SubElement(spec, 'Sockets')
    ids = [_int(it.get('id')) for it in items.findall('Item')]
    nxt = max(ids or [0]) + 1
    for nid, text in socket_items.items():
        el = ET.Element('Item', {'id': str(nxt)})
        el.text = '\n' + text.strip() + '\n'
        items.insert(len(items.findall('Item')), el)
        found = next((so for so in socks.findall('Socket') if so.get('nodeId') == str(nid)), None)
        if found is None:
            found = ET.SubElement(socks, 'Socket', {'nodeId': str(nid)})
        found.set('itemId', str(nxt))
        nxt += 1
    return ET.tostring(root, encoding='utf-8')


POBB = re.compile(r'^https?://pobb\.in/([A-Za-z0-9_\-]{4,40})/?(?:raw)?/?$')


def pobb_id(text: str) -> str | None:
    """'https://pobb.in/<id>' (a link people share builds with) -> its id; anything else -> None."""
    m = POBB.match((text or '').strip())
    return m.group(1) if m else None


def fetch_pobb(pid: str, timeout=12) -> str:
    """The build code behind a pobb.in link (its public /raw page; one request, only when the user presses)."""
    import urllib.request
    if not re.fullmatch(r'[A-Za-z0-9_\-]{4,40}', pid or ''):
        raise ValueError('pobb.in 링크가 아니에요.')
    req = urllib.request.Request(f'https://pobb.in/{pid}/raw', headers={'User-Agent': 'POE2-Coach (personal tool)'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError('빌드가 너무 커요.')
    return data.decode('utf-8', 'replace').strip()


def ninja_builds_url(league: str, ascendancy: str = '') -> str:
    """poe.ninja's build list page for the league (opened in the browser; the coach never fetches it)."""
    import urllib.parse
    slug = re.sub(r'[^a-z0-9]', '', (league or '').lower()) or 'standard'
    q = f'?class={urllib.parse.quote(ascendancy)}' if ascendancy and ascendancy != 'None' else ''
    return f'https://poe.ninja/poe2/builds/{slug}{q}'
