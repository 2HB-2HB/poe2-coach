"""Build data/*.json from: spec.py + templates_src.py (hand written), PoB2 1.0.1 Lua tables (mods, essences),
the collected case files and the verification results.

    python tools/build.py --pob <PathOfBuilding-PoE2>/src/Data --cases <dir with cases/ verify/ reference/> --app <repo>/app
Nothing here changes the app. Weights and odds are never invented: they stay null ("미확인")."""
import argparse
import json
import re
import sys
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pob_mods  # noqa: E402
import spec  # noqa: E402
import templates_src as tsrc  # noqa: E402

LEVELS = ['low', 'mid', 'high', 'mirror']
LEVEL_KO = {'low': '저자본', 'mid': '중자본', 'high': '고자본', 'mirror': '미러급'}
TAKE = {'low': 3, 'mid': 4, 'high': 5, 'mirror': 6}
LORD = {'Amanamu': ('아마나무', 'Omen of the Liege'), 'Kurgal': ('쿠르갈', 'Omen of the Blackblooded'), 'Ulaman': ('울라만', 'Omen of the Sovereign')}

TAGS = {
    'bow': ['bow', 'ranged', 'two_hand_weapon', 'twohand', 'weapon'], 'crossbow': ['crossbow', 'ranged', 'two_hand_weapon', 'twohand', 'weapon'],
    'trap': ['trap', 'ranged', 'two_hand_weapon', 'twohand', 'weapon'], 'dagger': ['dagger', 'one_hand_weapon', 'onehand', 'weapon'],
    'one_hand_sword': ['sword', 'one_hand_weapon', 'onehand', 'weapon'], 'two_hand_sword': ['sword', 'two_hand_weapon', 'twohand', 'weapon'],
    'one_hand_mace': ['mace', 'one_hand_weapon', 'onehand', 'weapon'], 'two_hand_mace': ['mace', 'two_hand_weapon', 'twohand', 'weapon'],
    'spear': ['spear', 'one_hand_weapon', 'onehand', 'weapon'], 'quarterstaff': ['warstaff', 'two_hand_weapon', 'twohand', 'weapon'],
    'talisman': ['talisman', 'two_hand_weapon', 'twohand', 'weapon'], 'wand': ['wand', 'onehand'], 'staff': ['staff', 'twohand'],
    'sceptre': ['sceptre', 'onehand'], 'quiver': ['quiver'], 'focus': ['armour', 'focus', 'int_armour'], 'ring': ['ring'], 'amulet': ['amulet'],
    'belt': ['belt'], 'tower_shield': ['armour', 'shield', 'str_armour', 'str_shield'],
    'buckler': ['armour', 'buckler', 'dex_armour', 'dex_shield', 'shield'], 'targe': ['armour', 'shield', 'str_dex_armour', 'str_dex_shield', 'targe'],
    'crest_shield': ['armour', 'shield', 'crest', 'str_int_armour', 'str_int_shield'],
    'ruby': ['strjewel', 'jewel'], 'emerald': ['dexjewel', 'jewel'], 'sapphire': ['intjewel', 'jewel'],
    'life_flask': ['life_flask', 'flask'], 'mana_flask': ['mana_flask', 'flask'], 'charm': ['utility_flask', 'flask'],
}
for _s in ('body_armour', 'helmet', 'gloves', 'boots'):
    for _a in spec.ATTR:
        TAGS[f'{_s}_{_a}'] = ['armour', _s, _a + '_armour']
CLASS_KO = {'tower_shield': '타워 방패(방어도)', 'buckler': '버클러(회피)', 'targe': '타지(방어도/회피)', 'crest_shield': '문장 방패(방어도/보호막)',
            'ruby': '루비', 'emerald': '에메랄드', 'sapphire': '사파이어', 'life_flask': '생명력 플라스크', 'mana_flask': '마나 플라스크', 'charm': '호신부'}
SHIELD_ATTR = {'tower_shield': 'str', 'buckler': 'dex', 'targe': 'str_dex', 'crest_shield': 'str_int'}
ESS_KEY = {'one_hand_sword': 'One Hand Sword', 'two_hand_sword': 'Two Hand Sword', 'one_hand_mace': 'One Hand Mace', 'two_hand_mace': 'Two Hand Mace',
           'quarterstaff': 'Warstaff', 'trap': 'TrapTool', 'tower_shield': 'TowerShield', 'crest_shield': 'CrestShield'}
ALLOY_KEY = {'staff': 'Staves', 'focus': 'Foci', 'quarterstaff': 'Quarterstaves', 'body_armour': 'Body Armours', 'boots': 'Boots', 'gloves': 'Gloves',
             'one_hand_sword': 'One Hand Swords', 'two_hand_sword': 'Two Hand Swords', 'one_hand_mace': 'One Hand Maces', 'two_hand_mace': 'Two Hand Maces',
             'tower_shield': 'Tower Shields', 'crest_shield': 'Crest Shields'}
# socketed runes that let an item roll an extra mod family (PoB ModRunes.lua "Can roll ... modifiers"): slot -> [(rune, spawn tag)]
RUNE_POOL = {'gloves': [("Kolr's Hunt", 'marksman'), ("Katla's Gloom", 'decay')], 'boots': [("Uhtred's Sidereus", 'chronomancy')],
             'helmet': [("Vorana's Carnage", 'berserking')], 'body_armour': [("Medved's Tending", 'soul')]}
WEAPON_RUNE = [("Thrud's Might", 'destruction')]
WEAPONS = {'bow', 'crossbow', 'trap', 'dagger', 'one_hand_sword', 'two_hand_sword', 'one_hand_mace', 'two_hand_mace', 'spear', 'quarterstaff', 'talisman', 'wand', 'staff'}
# case-file purpose tags -> canonical words, and which canonical words fit which of our purposes
SYN = [('physical', 'physical'), ('crit', 'crit'), ('cast', 'cast'), ('spell', 'spell'), ('all spell', 'spell'), ('minion', 'minion'), ('ally', 'ally'),
       ('rarity', 'rarity'), ('resist', 'res'), ('life', 'life'), ('energy', 'es'), ('spirit', 'spirit'), ('mana', 'mana'), ('movement', 'speed'),
       ('cold', 'cold'), ('fire', 'fire'), ('lightning', 'lightning'), ('chaos', 'chaos'), ('elemental', 'elemental'), ('poison', 'chaos'), ('bleed', 'chaos'),
       ('ignite', 'fire'), ('grenade', 'grenade'), ('slam', 'slam'), ('aftershock', 'slam'), ('shapeshift', 'shapeshift'), ('companion', 'companion'),
       ('block', 'block'), ('armour', 'armour'), ('evasion', 'evasion'), ('deflection', 'evasion'), ('projectile', 'projectile'), ('melee', 'melee'),
       ('charm', 'charm'), ('flask', 'flask'), ('charge', 'flask'), ('aura', 'aura'), ('puppet', 'minion'), ('reservation', 'spirit'), ('attack', 'attack'),
       ('impale', 'trap'), ('trap', 'trap'), ('cooldown', 'cooldown'), ('warcry', 'warcry'), ('rage', 'warcry'), ('curse', 'ailment'), ('ailment', 'ailment'), ('wither', 'ailment'), ('thorn', 'thorns'), ('extra_proj', 'extra'), ('bow', 'attack'), ('recovery', 'flask')]
FIT = {
    'physical_attack': {'physical'}, 'critical_attack': {'crit'}, 'fire_attack': {'fire'}, 'cold_attack': {'cold'}, 'lightning_attack': {'lightning'},
    'elemental_mixed_attack': {'elemental'}, 'chaos_ailment_attack': {'chaos'}, 'grenade': {'grenade'}, 'trap_utility': {'trap'}, 'slam': {'slam'},
    'shapeshift': {'shapeshift'}, 'companion': {'companion'}, 'all_spell': {'spell'}, 'fire_spell': {'fire'}, 'cold_spell': {'cold'},
    'lightning_spell': {'lightning'}, 'chaos_spell': {'chaos'}, 'physical_spell': {'physical'}, 'mana_spell': {'mana'}, 'minion': {'minion'},
    'ally_attack': {'ally'}, 'aura_spirit': {'aura', 'spirit'}, 'physical_bow': {'physical'}, 'fire_bow': {'fire'}, 'cold_bow': {'cold'},
    'lightning_bow': {'lightning'}, 'crit_bow': {'crit'}, 'extra_arrow': {'extra'}, 'spell_es': {'spell'}, 'defence_es': {'es'}, 'mana': {'mana'},
    'defence_res': {'res', 'armour', 'evasion', 'es'}, 'block': {'block'}, 'max_res': {'res'}, 'life_defence': {'life', 'res'}, 'spirit': {'spirit'},
    'pure_defence': {'armour', 'evasion', 'es'}, 'rarity': {'rarity'}, 'critical': {'crit'}, 'mana_caster': {'mana'}, 'melee_level': {'melee'},
    'life_res': {'life', 'res'}, 'caster': {'cast'}, 'speed_defence': {'speed'}, 'spell_level': {'spell'}, 'projectile_level': {'projectile'},
    'minion_level': {'minion'}, 'trap_level': {'trap'}, 'energy_shield': {'es'}, 'flask': {'flask'}, 'charm': {'charm'}, 'thorns': {'thorns'},
    'attack': {'attack'}, 'projectile': {'projectile'}, 'spell': {'spell'}, 'cold': {'cold'}, 'lightning': {'lightning'}, 'chaos': {'chaos'},
    'ailment_curse': {'ailment'}, 'warcry_rage': {'warcry'}, 'cooldown': {'cooldown'}, 'soul_life_mana': {'soul'},
    'life': {'life', 'flask'}, 'life_instant': {'life', 'flask'}, 'minion_life': {'minion'}, 'guard': {'charm'}, 'duration': {'charm'}, 'recovery': {'life'},
}


ATT = {'physical_attack', 'critical_attack', 'fire_attack', 'cold_attack', 'lightning_attack', 'elemental_mixed_attack', 'chaos_ailment_attack', 'melee_level',
       'projectile_level', 'slam', 'grenade', 'trap_utility', 'shapeshift', 'companion', 'physical_bow', 'fire_bow', 'cold_bow', 'lightning_bow', 'crit_bow',
       'extra_arrow', 'ailment_curse', 'attack', 'projectile'}
SPE = {'all_spell', 'fire_spell', 'cold_spell', 'lightning_spell', 'chaos_spell', 'physical_spell', 'mana_spell', 'spell_es', 'mana', 'caster', 'spell_level', 'spell'}
DEFN = {'defence_res', 'block', 'max_res', 'life_defence', 'spirit', 'pure_defence', 'life_res', 'speed_defence', 'rarity', 'mana_caster', 'critical',
        'warcry_rage', 'cooldown', 'soul_life_mana', 'flask', 'charm', 'thorns', 'energy_shield', 'defence_es'}
FAMILY = {'attack': ATT, 'spell': SPE, 'defence': DEFN}
FAMILY_WORD = {'attack': {'attack', 'physical', 'crit', 'fire', 'cold', 'lightning', 'elemental', 'projectile', 'melee', 'slam', 'trap'},
               'spell': {'spell', 'cast', 'mana', 'fire', 'cold', 'lightning', 'chaos'}, 'defence': {'res', 'life', 'armour', 'evasion', 'es', 'block', 'speed'}}


def canon(words):
    out = set()
    for w in words:
        w = w.lower().replace('-', '_')
        for k, v in SYN:
            if k.replace(' ', '_') in w.replace(' ', '_'):
                out.add(v)
    return out


RES = {'FireResistance', 'ColdResistance', 'LightningResistance', 'ChaosResistance'}


def method_routes(slot, cat, level, tg):
    """Other ways seen in 1.0.x posts that fit this slot (methods.json says where)."""
    out, plain = [], [t for t in tg if t['source'] == 'normal']
    first = ['T25_rune_first'] if any(t['source'] == 'rune_unlocked' for t in tg) else []
    if level in ('mid', 'high') and len(plain) >= 2 and slot not in ('trap', 'quiver'):
        out.append({'when': '베이스가 싸고, 분열의 오브 없이 핵심 두 줄을 한꺼번에 잠그고 싶을 때', 'route': [*first, 'T26_bulk_double_fracture', 'T05_desecrate_finish']})
    if level in ('low', 'mid') and len(plain) >= 2 and slot not in ('trap', 'quiver'):
        out.append({'when': '싼 흰/마법 베이스에서 접두 하나 + 접미 하나를 먼저 잠그고 시작할 때', 'route': [*first, 'T38_magic_double_fracture', 'T05_desecrate_finish']})
    if any(t.get('group') in RES for t in tg):
        out.append({'when': '저항 등급은 좋은데 종류가 틀렸을 때', 'route': ['T27_flux_resistance']})
    if level in ('high', 'mirror') and cat not in ('sceptre',):
        out.append({'when': '좋은 줄이 이미 있는 비싼 베이스의 빈칸 두 개를 엑잘로 채울 때', 'route': ['T28_junk_blocker', 'T05_desecrate_finish']})
    if slot in ('ring', 'amulet', 'belt'):
        out.append({'when': '시전자·소환수 전용 옵션이나 특수 베이스가 필요할 때', 'route': ['T29_genesis_start']})
    if slot == 'amulet':
        out.append({'when': '완성 뒤, 타락 전에', 'route': ['T31_anoint']})
    if cat == 'armour':
        out.append({'when': '룬 보호막이 필요할 때(타락·축성 전)', 'route': ['T32_runeforge_ward']})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pob', required=True)
    ap.add_argument('--cases', required=True)
    ap.add_argument('--app', required=True)
    a = ap.parse_args()
    sys.path.insert(0, a.app)
    from poe2coach.craft import moddb          # Korean wording only
    from poe2coach import datastore
    pob, src, out = Path(a.pob), Path(a.cases), HERE.parent / 'data'
    out.mkdir(exist_ok=True)

    def dump(name, obj, rows=None):
        """rows = key of the big list/dict: written one entry per line (small file, readable diffs)."""
        def j(x):
            return json.dumps(x, ensure_ascii=False, separators=(',', ':'))
        if not rows:
            text = json.dumps(obj, ensure_ascii=False, indent=1)
        else:
            parts = []
            for k, v in obj.items():
                if k not in rows:
                    parts.append(f'{j(k)}: {j(v)}')
                elif isinstance(v, list):
                    parts.append(f'{j(k)}: [\n' + ',\n'.join(j(x) for x in v) + '\n]')
                else:
                    parts.append(f'{j(k)}: {{\n' + ',\n'.join(f'{j(a)}: {j(b)}' for a, b in v.items()) + '\n}')
            text = '{\n' + ',\n'.join(parts) + '\n}'
        (out / name).write_text(text + '\n', encoding='utf-8')

    ko_line = moddb.ko_line
    ref = json.loads((src / 'reference/poe2db_reference.json').read_text(encoding='utf-8'))
    ko_ref = {k.replace('_', ' '): v['ko'] for k, v in ref['korean_names'].items() if isinstance(v, dict) and 'ko' in v}

    def ko_name(en):
        return ko_ref.get(en.replace("'", '')) or ko_ref.get(en) or datastore.ko_name(en) or None

    # ------------------------------------------------------------ mods and pools
    tables = {'gear': pob_mods.parse(pob / 'ModItem.lua'), 'jewel': pob_mods.parse(pob / 'ModJewel.lua'),
              'flask': pob_mods.parse(pob / 'ModFlask.lua'), 'charm': pob_mods.parse(pob / 'ModCharm.lua'),
              'veiled': pob_mods.parse(pob / 'ModVeiled.lua'), 'blood': pob_mods.parse(pob / 'ModBloodmarked.lua'),
              'excl': pob_mods.parse(pob / 'ModItemExclusive.lua')}

    def table_of(c):
        return tables['jewel'] if c in ('ruby', 'emerald', 'sapphire') else tables['flask'] if c.endswith('_flask') else tables['charm'] if c == 'charm' else tables['gear']

    mods_out, pools, des, blood = {}, {}, {}, {}

    def keep(m):
        mods_out[m['id']] = {'group': m['group'], 'side': m['type'].lower(), 'level': m['level'], 'en': m['lines'],
                             'ko': [ko_line(x) for x in m['lines']]}
        return m['id']

    for c, tags in TAGS.items():
        t = set(tags) | {'default'}
        pools[c] = pob_mods.pool(table_of(c), t)
        for v in pools[c].values():
            for m in v:
                keep(m)
        des[c] = [m for m in tables['veiled'].values() if m['type'] in ('Prefix', 'Suffix') and pob_mods.can_roll(m, t)
                  and any(k in m['affix'] for k in LORD)] if c not in ('ruby', 'emerald', 'sapphire') else [
            m for m in tables['veiled'].values() if m['type'] in ('Prefix', 'Suffix') and pob_mods.can_roll(m, t)]
        blood[c] = [m for m in tables['blood'].values() if m['type'] in ('Prefix', 'Suffix') and pob_mods.can_roll(m, t)]
        for m in des[c] + blood[c]:
            keep(m)

    rune_pools = {}
    for c, tags in TAGS.items():
        sl = next((x for x in RUNE_POOL if c.startswith(x)), None)
        for rune, tag in RUNE_POOL.get(sl, []) + (WEAPON_RUNE if c in WEAPONS else []):
            t = set(tags) | {'default'}
            got = {}
            for m in tables['gear'].values():
                if m['type'] in ('Prefix', 'Suffix') and pob_mods.can_roll(m, t | {tag}) and not pob_mods.can_roll(m, t):
                    got.setdefault((m['group'], m['type'].lower()), []).append(m)
                    keep(m)
            for v in got.values():
                v.sort(key=lambda m: -m['level'])
            rune_pools.setdefault(c, {})[rune] = got

    essences = []
    for line in (pob / 'Essence.lua').read_text(encoding='utf-8').splitlines():
        m = re.search(r'name = "([^"]+)", type = "([^"]+)", tierLevel = (\d+), mods = \{(.*)\}, \},', line)
        if m:
            essences.append((m[1], int(m[3]), dict(re.findall(r'\["([^"]+)"\] = "([^"]+)"', m[4]))))

    def base_slot(c):
        for s in ('body_armour', 'helmet', 'gloves', 'boots'):
            if c.startswith(s):
                return s
        return c

    def ess_key(c):
        b = base_slot(c)
        return ESS_KEY.get(b, b.replace('_', ' ').title())

    def alloy_key(c):
        b = base_slot(c)
        return ALLOY_KEY.get(b, b.replace('_', ' ').title() + 's')

    crafted = defaultdict(list)          # class -> [{name, ko, kind, mod, side, group, level}]
    for c in TAGS:
        if c in ('ruby', 'emerald', 'sapphire') or 'flask' in c or c == 'charm':
            continue
        for name, lvl, mm in essences:
            mid = mm.get(ess_key(c))
            if not mid:
                continue
            mod = tables['gear'].get(mid) or tables['excl'].get(mid)
            kind = 'magic_essence' if re.match(r'(Lesser|Greater) ', name) else 'rare_essence'
            if kind == 'rare_essence' and mm and not name.startswith('Perfect') and name.split(' of ')[-1] not in (
                    'Hysteria', 'Delirium', 'Horror', 'Insanity', 'the Abyss', 'the Breach'):
                kind = 'magic_essence'
            side, lvl2, grp = (mod['type'].lower() or None, mod['level'], mod['group']) if mod else (None, None, None)
            if mod and not side:            # 'Armour, Evasion and Energy Shield' / 'Strength, Dexterity or Intelligence' display lines
                rng = re.search(r'\([^)]*\)', mod['lines'][0])[0]
                want = r'^Local\w*(Armour|Evasion|EnergyShield)\w*$' if 'Energy Shield' in mod['lines'][0] else r'^(Strength|Dexterity|Intelligence|Percentage\w+)$'
                same = [(m, sd) for (g, sd), v in pools[c].items() if re.match(want, g) for m in v if len(m['lines']) == 1 and m['lines'][0].lstrip('+').startswith(rng)]
                if same:
                    side, lvl2, grp = same[0][1], same[0][0]['level'], same[0][0]['group'] if 'Energy Shield' in mod['lines'][0] else None
                else:
                    side = 'suffix' if 'Strength' in mod['lines'][0] else 'prefix'
            crafted[c].append({'name': name, 'ko': ko_name(name), 'kind': kind, 'group': grp,
                               'side': side, 'mod_level': lvl2,
                               'en': mod['lines'] if mod else [mid], 'ko_text': [ko_line(x) for x in mod['lines']] if mod else []})
        for al in ref['alloys'].values():
            for row in al['mod_table']:
                if alloy_key(c) in row['classes']:
                    crafted[c].append({'name': al['name'], 'ko': ko_name(al['name']), 'kind': 'alloy', 'group': None, 'side': row['side'],
                                       'mod_level': row['mod_level'], 'en': [row['mod']], 'ko_text': [ko_line(row['mod'])]})
        for ename, e in ref['essences_new'].items():
            for row in e['mod_table']:
                if isinstance(row['classes'], list) and alloy_key(c) in row['classes'] and not any(x['name'] == ename.replace('_', ' ') for x in crafted[c]):
                    crafted[c].append({'name': ename.replace('_', ' '), 'ko': ko_name(ename.replace('_', ' ')), 'kind': 'rare_essence', 'group': None,
                                       'side': row['side'], 'mod_level': row.get('mod_level'), 'en': [row['mod']], 'ko_text': [ko_line(row['mod'])]})

    app_mods = {m['id']: m for m in datastore.pob_items()['mods']}
    stale = []
    for mid, m in tables['gear'].items():
        o = app_mods.get(mid)
        if m['type'] in ('Prefix', 'Suffix') and any(w > 0 for _k, w in m['spawn']):
            if o is None:
                stale.append({'id': mid, 'kind': 'missing_in_app', 'new': m['lines'], 'level': m['level']})
            elif [x.replace(' / ', '\n') for x in m['lines']] != [x.replace(' / ', '\n') for x in o['lines']] or m['level'] != o.get('level'):
                stale.append({'id': mid, 'kind': 'value_changed', 'app': o['lines'], 'app_level': o.get('level'), 'new': m['lines'], 'level': m['level']})
    for mid, m in tables['blood'].items():
        if mid not in app_mods and m['type'] in ('Prefix', 'Suffix'):
            stale.append({'id': mid, 'kind': 'bloodmark_missing_in_app', 'new': m['lines'], 'level': m['level']})

    dump('mod_groups.json', {
        'meta': {'game_patch': '1.0.1', 'source': 'Path of Building Community (PoE2) v0.28.1, commit cce19dd, 2026-12-24: ModItem, ModJewel, ModFlask, ModCharm, ModVeiled, ModBloodmarked, Essence; alloys from poe2db.tw (read 2026-12-28)',
                 'weights': None, 'weights_note': '공식 가중치는 공개되지 않아 넣지 않았어요(미확인). PoB2는 붙을 수 있는지(1/0)만 알려줘요.',
                 'tier_note': '등급 목록은 좋은 것(1등급)부터예요.'},
        'mods': mods_out,
        'classes': {c: {'ko': CLASS_KO.get(c), 'tags': TAGS[c],
                        'pool': {f'{g}|{s}': [m['id'] for m in v] for (g, s), v in sorted(pools[c].items())},
                        'desecrated': [m['id'] for m in des[c]], 'bloodmark': [m['id'] for m in blood[c]],
                        'rune_unlocked': {r: {f'{g}|{sd}': [m['id'] for m in v] for (g, sd), v in sorted(x.items())} for r, x in rune_pools.get(c, {}).items()}, 'crafted': crafted.get(c, [])}
                    for c in TAGS}}, rows=('mods', 'classes'))
    dump('app_stale_mods.json', {'note': '앱 pob_items.json(PoB2 v0.26.0)과 1.0.1(v0.28.1)의 차이. 앱은 고치지 않고 기록만 했어요.', 'count': len(stale),
                                 'by_kind': dict(Counter(x['kind'] for x in stale)), 'rows': stale}, rows=('rows',))

    # ------------------------------------------------------------ prices
    price = {}
    for cat, d in ref['prices'].items():
        if isinstance(d, dict) and 'items' in d:
            for n, v in d['items'].items():
                if isinstance(v, dict) and v.get('chaos') is not None:
                    price[n] = {'chaos': v['chaos'], 'shown': v['shown'], 'read_at_utc': d['read_at_utc'], 'url': d['url']}

    ex = json.loads((HERE / 'prices_extra.json').read_text(encoding='utf-8'))
    for n, per in ex['per_chaos'].items():
        price[n] = {'chaos': round(1 / per, 4), 'shown': f'1 chaos = {per}', 'read_at_utc': ex['read_at_utc'], 'url': ex['url']}

    for m in ex.get('more', []):
        for n, v in list(m.get('chaos', {}).items()) + [(k, 1 / x) for k, x in m.get('per_chaos', {}).items()]:
            price[n] = {'chaos': round(v, 4), 'shown': f'{round(v, 2)} chaos', 'read_at_utc': m['read_at_utc'], 'url': m['url']}

    # ------------------------------------------------------------ cases
    ver = {}
    for f in sorted((src / 'verify').glob('v?_result.json')):
        for r in json.loads(f.read_text(encoding='utf-8'))['checked']:
            ver[r['id']] = r
    ALIAS = {'ko-bow-phys-570-01': 'bow-phys-fubgun-budget-01', 'm-fracture-chaos-staff-01': 'staff-allspell-mirror-01',
             'ring-biostatic-reforge-01': 'm-reforge-ring-01', 'm-alloy-loop-01': 'ko-amulet-spirit-loop-01'}
    cases, dropped, slots_all = [], [], {'weapon': spec.MARTIAL, 'two_hand_weapon': ['two_hand_sword', 'two_hand_mace', 'quarterstaff', 'bow', 'crossbow', 'talisman', 'trap'],
                                         'one_hand_weapon': ['dagger', 'one_hand_sword', 'one_hand_mace', 'spear']}
    for f in sorted((src / 'cases').glob('*.json')):
        for c in json.loads(f.read_text(encoding='utf-8'))['cases']:
            if c['id'] in ALIAS:
                dropped.append({'id': c['id'], 'same_as': ALIAS[c['id']]})
                continue
            v = ver.get(c['id'])
            if v:
                c['evidence_first_pass'] = c['evidence']
                c['evidence'] = v.get('evidence_should_be') or c['evidence']
                if v.get('patch'):
                    c['source']['patch_checked'] = v['patch']
                if v.get('published') and not c['source'].get('published'):
                    c['source']['published'] = v['published']
                c['verification'] = {'status': v['status'], 'corrections': v.get('corrections') or [], 'rule_violations': v.get('rule_violations') or [],
                                     'finished_item_shown': v.get('finished_item_shown'), 'note': v.get('note')}
            else:
                c['verification'] = {'status': 'single_read', 'corrections': [], 'rule_violations': [], 'finished_item_shown': None,
                                     'note': '한 번만 읽음(2차 대조 안 함)'}
            c['slots_expanded'] = sorted({y for s in c['slots'] for y in slots_all.get(s, [s])})
            c['purpose_canonical'] = sorted(canon(c['purpose']))
            cases.append(c)
    cases += json.loads((HERE / 'user_cases.json').read_text(encoding='utf-8'))
    for c in cases:
        c.setdefault('slots_expanded', c['slots'])
        c.setdefault('purpose_canonical', sorted(canon(c['purpose'])))
    ids = {c['id'] for c in cases}
    dump('cases.json', {'meta': {'retrieved': '2026-12-28', 'count': len(cases), 'evidence': dict(Counter(c['evidence'] for c in cases)),
                                 'note': 'steps의 원래 기록 + verification.corrections(원문을 다시 읽고 고친 내용)를 같이 봐야 해요. 고친 내용이 우선이에요.',
                                 'evidence_values': {'real_craft': '작성자가 실제로 만든 결과를 보여 주거나 적음', 'author_guide': '글 가이드(완성품 증명 없음)',
                                                     'simulation': '계산기·시뮬레이터', 'theory': '예시·이론'}},
                        'merged_duplicates': dropped, 'cases': cases}, rows=('cases',))

    def is10(c):
        p = str(c['source'].get('patch_checked') or c['source'].get('patch') or '')
        return p.startswith('1.0') or '1.0' in p[:12]

    dump('prices.json', {'meta': {'snapshot': 'poe.ninja, Conquerors of Wraeclast, 2026-12-28 00:12 UTC', 'unit': 'chaos', 'divine_in_chaos': 23, 'divine_in_exalted': 371,
                                  'warning': '시세는 계속 바뀌어요. 코치에 넣을 땐 이 값 대신 실시간 시세를 쓰세요.'},
                         'items': price,
                         'market_notes': [dict(p, file=f.stem) for f in sorted((src / 'cases').glob('*.json'))
                                          for p in json.loads(f.read_text(encoding='utf-8')).get('price_points', []) if isinstance(p, dict)],
                         'budget_levels': json.loads((HERE / 'budget_levels.json').read_text(encoding='utf-8'))}, rows=('items', 'market_notes'))

    dump('templates.json', {'meta': {'note': '공통 제작 틀. recipes.json은 이 id만 부르고 부위별 값(재화·목표·등급)을 params로 넣어요.', 'rule_status': {
        'official': '공식 패치 노트/설명', 'game_text': '게임 안 설명문(데이터에서 추출)', 'player_reported': '플레이어의 실제 결과 보고', 'guide': '가이드 설명',
        'unconfirmed': '확인 안 됨'}}, 'templates': list(tsrc.T.values()),
        'recovery_table': [{'state': s, 'next': n, 'can_lose': l} for s, n, l in tsrc.RECOVERY]})
    miss = sorted({i for t in tsrc.T.values() for i in t['evidence_cases'] if i not in ids and i not in ALIAS})
    if miss:
        raise SystemExit(f'template evidence not in cases: {miss}')

    # ------------------------------------------------------------ targets and recipes
    DEF = {'%': r'^Local(IncreasedPhysicalDamageReductionRatingPercent|PhysicalDamageReductionRatingPercent|EvasionRatingIncreasePercent|EnergyShieldPercent|ArmourAndEvasion|ArmourAndEnergyShield|EvasionAndEnergyShield)$',
           '+': r'^Local(PhysicalDamageReductionRating|EvasionRating|EnergyShield|Base(ArmourAndEvasionRating|ArmourAndEnergyShield|EvasionRatingAndEnergyShield))$',
           '%B': r'^LocalIncreased\w+AndBase$', '%L': r'^LocalIncreased\w+AndLife$'}
    DEF_KO = {'%': '방어 수치 증가 %(베이스 종류에 맞는 것)', '+': '방어 수치 추가', '%B': '방어 수치 추가+증가(하이브리드)', '%L': '방어 수치 증가+생명력'}

    def find(c, entry):
        """-> [(group, side, tiers best first)] for one class."""
        if entry in DEF:
            hit = [(g, s, v) for (g, s), v in pools[c].items() if re.match(DEF[entry], g)]
        else:
            hit = [(g, s, v) for (g, s), v in pools[c].items() if g == entry]
        return hit[0] if hit else None

    CUR_MIN = {'low': 35, 'mid': 50}

    def accept(tiers, level):
        if level in CUR_MIN:
            ok = [m for m in tiers if m['level'] >= CUR_MIN[level]]
            return tiers[:max(len(ok), 3 if level == 'low' else 2)]       # never pickier than the dearer levels
        return tiers[:2] if level == 'high' else tiers[:1]

    def target(slot, classes, entry, level, required):
        row = {'key': entry, 'required': required}
        if entry.startswith('D:'):
            g = entry[2:]
            hit = next((m for m in des[classes[0]] if m['group'] == g), None)
            if not hit:
                raise SystemExit(f'{slot}: desecrated {g} not in pool of {classes[0]}')
            lord = next((k for k in LORD if k in hit['affix']), None)
            row.update(source='desecrated', group=g, side=hit['type'].lower(), lord=lord, lord_ko=LORD[lord][0] if lord else None,
                       mod_id=hit['id'], ko=' / '.join(ko_line(x) for x in hit['lines']), en=' / '.join(hit['lines']), min_mod_level=hit['level'])
            return row
        if entry.startswith('R:'):
            rune, g = entry[2:].split('|')
            (g_, side), tiers = next(((k, v) for k, v in rune_pools[classes[0]][rune].items() if k[0] == g), ((None, None), None))
            if not tiers:
                raise SystemExit(f'{slot}: {g} not opened by {rune}')
            acc = accept(tiers, level)
            row.update(source='rune_unlocked', rune=rune, rune_ko=ko_name(rune), side=side, group=g, tiers_total=len(tiers),
                       accept_tiers=f'1~{len(acc)}등급' if len(acc) > 1 else '1등급', ko=' / '.join(ko_line(x) for x in acc[-1]['lines']),
                       best_ko=' / '.join(ko_line(x) for x in tiers[0]['lines']), min_mod_level=min(m['level'] for m in acc), top_mod_level=tiers[0]['level'])
            return row
        if entry.startswith('C:'):
            n = entry[2:]
            hit = next((x for x in crafted[classes[0]] if x['name'] == n), None)
            if not hit:
                raise SystemExit(f'{slot}: crafted {n} not for {classes[0]}')
            row.update(source='crafted', currency=n, currency_ko=hit['ko'], side=hit['side'], ko=' / '.join(hit['ko_text']), en=' / '.join(hit['en']),
                       min_mod_level=hit['mod_level'], group=hit['group'])
            return row
        found = {c: find(c, entry) for c in classes}
        found = {c: f for c, f in found.items() if f}
        if not found:
            raise SystemExit(f'{slot}: {entry} not in any class pool')
        c0 = next(iter(found))
        g, side, tiers = found[c0]
        acc = accept(tiers, level)
        row.update(source='normal', side=side, group=g if entry not in DEF else None, group_by_class={c: f[0] for c, f in found.items()} if entry in DEF or len(found) != len(classes) else None,
                   tiers_total=len(tiers), accept_tiers=f'1~{len(acc)}등급' if len(acc) > 1 else '1등급',
                   ko=' / '.join(ko_line(x) for x in acc[-1]['lines']) if entry not in DEF else DEF_KO[entry], best_ko=' / '.join(ko_line(x) for x in tiers[0]['lines']),
                   min_mod_level=min(m['level'] for m in acc), top_mod_level=tiers[0]['level'],
                   family_below_currency_min=(tiers[0]['level'] < CUR_MIN.get(level, 50)) or None)
        return row

    TYPE = {'bow': ('Bow', None), 'crossbow': ('Crossbow', None), 'trap': ('Trap', None), 'dagger': ('Dagger', None), 'one_hand_sword': ('One Hand Sword', None),
            'two_hand_sword': ('Two Hand Sword', None), 'one_hand_mace': ('One Hand Mace', None), 'two_hand_mace': ('Two Hand Mace', None), 'spear': ('Spear', None),
            'quarterstaff': ('Staff', 'Warstaff'), 'talisman': ('Talisman', None), 'wand': ('Wand', None), 'staff': ('Staff', None), 'sceptre': ('Sceptre', None),
            'quiver': ('Quiver', None), 'focus': ('Focus', None), 'ring': ('Ring', None), 'amulet': ('Amulet', None), 'belt': ('Belt', None),
            'tower_shield': ('Shield', 'Armour'), 'buckler': ('Shield', 'Evasion'), 'targe': ('Shield', 'Armour/Evasion'), 'crest_shield': ('Shield', 'Armour/Energy Shield')}
    SUB = {'str': 'Armour', 'dex': 'Evasion', 'int': 'Energy Shield', 'str_dex': 'Armour/Evasion', 'str_int': 'Armour/Energy Shield', 'dex_int': 'Evasion/Energy Shield'}
    for _s, _t in (('body_armour', 'Body Armour'), ('helmet', 'Helmet'), ('gloves', 'Gloves'), ('boots', 'Boots')):
        for _a in spec.ATTR:
            TYPE[f'{_s}_{_a}'] = (_t, SUB[_a])
    all_bases = moddb._data()['bases'].values()

    # bases that only exist as part of a unique item: PoB2 marks them hidden, the app's own list does not say so
    names = Counter()
    unique_only = set()
    for f in sorted((pob / 'Bases').glob('*.lua')):
        for block in f.read_text(encoding='utf-8').split('itemBases[')[1:]:
            nm = re.search(r'\bname = "([^"]+)"', block)
            if nm:
                names[nm[1]] += 'hidden = true' not in block
    unique_only = {n for n, v in names.items() if not v}

    def candidates(cl, groups):
        """Best-level bases on which every wanted normal group can roll (some staves and wands are locked to one element)."""
        rows, locked = [], 0
        per = 5 if len(cl) == 1 else 1
        for c in cl:
            if c not in TYPE:
                continue
            fit = []
            for b in all_bases:
                if (b.type, b.sub_type) != TYPE[c] or b.tags & {'not_for_sale', 'demigods', 'runeforged'} or b.name in unique_only:
                    continue
                have = {g for g, _s in pob_mods.pool(tables['gear'], {t for t in b.tags if not t.startswith('genesis_tree')} | {'default'})}
                if groups.get(c, set()) <= have:
                    fit.append(b)
                else:
                    locked += 1
            fit.sort(key=lambda b: (-b.level, b.name))
            rows += [{'name': b.name, 'ko': datastore.ko_name(b.name), 'base_level': b.level, 'class': c, **({'implicit': b.implicit.replace('\n', ' / ')} if b.implicit else {})} for b in fit[:per]]
        return rows, locked

    recipes, coverage, cand_cache = [], [], {}
    real_ids = {c['id']: c for c in cases}
    for slot, purpose, pko, order, note, classes in spec.P:
        sko, cat, sclasses = spec.SLOTS[slot]
        cl = classes or sclasses or [f'{slot}_{x}' for x in spec.ATTR]
        jew, flk = cat == 'jewel', cat == 'flask'
        for level in LEVELS:
            rid = f'{slot}.{purpose}.{level}'
            every = [c for c in cases if slot in c['slots_expanded'] and c.get('budget_level') == level and is10(c)
                     and (set(c['purpose_canonical']) & FIT.get(purpose, set()))]
            fits = [c for c in every if slot in c['slots'] and len(c['slots']) <= 2]        # about this slot
            generic = [c['id'] for c in every if c not in fits]                              # a method for many slots
            fam = next((f for f in FAMILY if purpose in FAMILY[f]), None)
            near = [c['id'] for c in cases if slot in c['slots_expanded'] and len(c['slots']) <= 2 and c.get('budget_level') == level and is10(c)
                    and c not in every and fam and set(c['purpose_canonical']) & FAMILY_WORD[fam]]
            bad = [c['id'] for c in every if c['verification']['rule_violations']]
            ev = {k: [c['id'] for c in fits if c['evidence'] == k] for k in ('real_craft', 'author_guide', 'simulation', 'theory')}
            basis = 'real_craft' if ev['real_craft'] else 'author_guide' if ev['author_guide'] else 'simulation' if ev['simulation'] else 'theory' if ev['theory'] else 'none'
            if (flk and level in ('high', 'mirror')) or (jew and level == 'mirror'):
                recipes.append({'id': rid, 'slot': slot, 'slot_ko': sko, 'purpose': purpose, 'purpose_ko': pko, 'level': level, 'level_ko': LEVEL_KO[level],
                                'applicable': False, 'reason': '마법 등급까지만 있어서 두 줄이면 완성이라 이 단계가 따로 없어요.' if flk else
                                '1.0.1에서 읽을 수 있는 미러급 주얼 제작 자료가 없고, 예전 5줄 주얼 방식은 1.0에서 막혔어요.', 'evidence': ev, 'evidence_basis': basis})
                coverage.append((slot, purpose, level, 'n/a'))
                continue
            n = {'low': 1, 'mid': 2}[level] if flk else {'low': 2, 'mid': 3, 'high': 4}[level] if jew else TAKE[level]
            tg = [target(slot, cl, e, level, i < max(2, n - 1) if not flk else True) for i, e in enumerate(order[:n])]
            side = Counter(t['side'] for t in tg)
            lim = 1 if flk else 2 if jew else 3
            for s in ('prefix', 'suffix'):
                if side[s] > lim:
                    raise SystemExit(f'{rid}: {side[s]} {s} targets')
            if sum(t['source'] == 'crafted' for t in tg) > 1 or sum(t['source'] == 'desecrated' for t in tg) > 1:
                raise SystemExit(f'{rid}: too many crafted/desecrated')
            optional = [{k: v for k, v in target(slot, cl, e, level, False).items() if k in ('key', 'source', 'side', 'group', 'ko', 'accept_tiers')} for e in order[n:n + 2]]
            c0 = cl[0]
            ct = next((t for t in tg if t['source'] == 'crafted'), None)
            dt = next((t for t in tg if t['source'] == 'desecrated'), None)
            normal_groups = {t.get('group') for t in tg if t['source'] == 'normal'}
            gre = [x for x in crafted.get(c0, []) if x['name'].startswith('Greater ') and x['group'] in normal_groups]
            if not gre and '%' in [t['key'] for t in tg]:
                gre = [x for x in crafted.get(c0, []) if x['name'] == 'Greater Essence of Enhancement']
            rare_ess = []
            for x in crafted.get(c0, []):
                if x['kind'] in ('rare_essence', 'alloy') and (
                        (cat == 'martial' and x['name'] in ('Perfect Essence of Battle', 'Bloodbound Essence')
                         or cat == 'martial' and x['name'].startswith('Perfect Essence of') and any(k in purpose for k in {'Flames': ['fire', 'mixed'], 'Ice': ['cold', 'mixed'],
                             'Electricity': ['lightning', 'mixed'], 'Abrasion': ['physical', 'critical', 'slam']}.get(x['name'].split()[-1], []))) or
                        (cat == 'caster' and x['name'] in ('Perfect Essence of Sorcery', 'Celestial Alloy', 'Transcendent Alloy')) or
                        (cat in ('jewellery', 'armour', 'quiver', 'sceptre') and x['kind'] == 'alloy')):
                    rare_ess.append({'name': x['name'], 'ko': x['ko'], 'side': x['side'], 'text': ' / '.join(x['ko_text'])})
            lord = dt['lord'] if dt else None
            lord_ok = cat in ('martial', 'caster', 'jewellery')
            grade = {'low': 'Greater ', 'mid': 'Greater ', 'high': 'Perfect ', 'mirror': 'Perfect '}[level]
            bone = {'low': 'Preserved ', 'mid': 'Preserved ', 'high': 'Ancient ', 'mirror': 'Ancient '}[level] + (
                'Jawbone' if cat in ('martial', 'caster', 'sceptre', 'quiver') else 'Collarbone' if cat == 'jewellery' else 'Rib')
            mark = {'martial': 'Iron', 'caster': 'Iron', 'sceptre': 'Iron', 'quiver': 'Iron', 'armour': 'Hide', 'jewellery': 'Gold'}.get(cat)
            mark = 'Hide' if slot == 'belt' else mark            # game text: Hide = armour or belt, Gold = amulet or ring
            mark = {'Iron': ('Sanguine Iron', 'Sovereign Iron'), 'Hide': ('Incurable Hide', 'Undying Hide'), 'Gold': ('Auric Gold', 'Eternal Gold')}[mark][0 if level in ('low', 'mid') else 1] if mark else None
            params = {'transmute': f'{grade}Orb of Transmutation', 'augment': f'{grade}Orb of Augmentation', 'regal': f'{grade}Regal Orb' if level != 'low' else 'Regal Orb',
                      'exalt': {'low': 'Exalted Orb', 'mid': 'Greater Exalted Orb'}.get(level, 'Perfect Exalted Orb'),
                      'chaos': {'low': 'Chaos Orb', 'mid': 'Greater Chaos Orb', 'high': 'Chaos Orb', 'mirror': 'Chaos Orb'}[level], 'bone': bone,
                      'lord_omen': LORD[lord][1] if lord and lord_ok else None, 'mark': mark}
            if jew:                      # jewel mods are level 1: better currency only costs more
                params.update(transmute='Orb of Transmutation', augment='Orb of Augmentation')
                params['liquid_emotion'] = '목표 옵션을 주는 액화 감정'
            reserve = dt['side'] if dt else (tg[-1]['side'] if tg else None)
            two_h = slot in ('bow', 'crossbow', 'trap', 'two_hand_sword', 'two_hand_mace', 'quarterstaff', 'talisman', 'staff', 'body_armour')
            if flk:
                route = ['T22_flask_charm']
            elif jew:
                route = ['T21_jewel']
            else:
                start_ess = bool(gre) and not ct
                if level == 'low':
                    route = ['T01_magic_two_mods', 'T02_essence_to_rare' if start_ess else 'T03_regal_to_rare', 'T04_exalt_fill_reserve']
                    route += ['T06_crafted_finish'] if ct else []
                    route += ['T05_desecrate_finish', 'T17_quality_sockets']
                elif level == 'mid':
                    route = ['T24_buy_semi_finished', 'T02_essence_to_rare' if start_ess else 'T03_regal_to_rare', 'T04_exalt_fill_reserve']
                    route += ['T06_crafted_finish'] if ct else []
                    route += ['T10_forgemark_repair', 'T05_desecrate_finish', 'T17_quality_sockets', 'T18_divine_sanctify']
                else:
                    route = ['T24_buy_semi_finished' if level == 'high' else 'T01_magic_two_mods', 'T03_regal_to_rare', 'T04_exalt_fill_reserve', 'T09_fracture_lock', 'T07_chaos_loop',
                             'T04_exalt_fill_reserve', 'T08_side_repair']
                    if slot in ('ring', 'amulet') and not ct and side['prefix'] <= 2 and len(tg) <= 5:
                        route.insert(4, 'T14_breach_quality')       # the quality line takes one prefix; before the chaos loop there is nothing worth keeping yet
                        route.insert(6, 'T14_breach_quality')       # the catalyst part comes after it
                    elif ct:
                        route.append('T06_crafted_finish')
                    route.append('T05_desecrate_finish')
                    route += ['T17_quality_sockets', 'T18_divine_sanctify']
                if cat in ('quiver', 'jewellery'):
                    route = [r for r in route if r != 'T17_quality_sockets']
            rune = next((t for t in tg if t['source'] == 'rune_unlocked'), None)
            if rune:
                route.insert(int(route[0].startswith('T24')), 'T25_rune_first')      # bought base: buy first, then the rune
                params['rune'], params['rune_ko'] = rune['rune'], rune['rune_ko']
            if 'T02_essence_to_rare' in route:
                want = [t.get('group') for t in tg[1:] + tg[:1]]        # the first target comes from the magic base
                e0 = min(gre, key=lambda x: want.index(x['group']) if x['group'] in want else 99)
                params['essence'], params['essence_ko'], params['essence_gives'] = e0['name'], e0['ko'], ' / '.join(e0['ko_text'])
            # what the general template leaves open for this route
            rsteps = {}
            for i, x in enumerate(route):
                if x.startswith('T04') and 'T09_fracture_lock' in route[i:]:
                    rsteps[i] = {'fill_to_mods': 4, 'note': '여기서는 옵션이 모두 4개가 될 때까지만 채워요. 5개가 되면 분열이 1/5로 떨어져요.'}
                if x.startswith('T09') and level == 'mirror':
                    rsteps[i] = {'preview_step': 3, 'note': '3단계(분열의 오브) 바로 앞에 T19로 결과를 미리 봐요. 신성한 오브는 그 전에 끝내요.'}
                if x.startswith('T14') and route.count(x) == 2:
                    rsteps[i] = {'only_steps': [1] if i == route.index(x) else [2, 3], 'note': '1단계(균열의 에센스)만 먼저 해요. 지울 접두가 아직 꽝이라 손해가 없어요.' if i == route.index(x) else '2~3단계(기폭제)를 이어서 해요.'}
                if x.startswith('T08') and any(y.startswith('T05') for y in route[i:]):
                    rsteps[i] = {'repair_with': 'annul', 'note': '훼손용으로 비워 둔 칸이 있으니 2C(소멸 + 그 쪽 엑잘)로 고쳐요. 카오스는 새 줄이 비워 둔 쪽에 붙을 수 있어요.'}
            if ct:
                params['crafted'], params['crafted_ko'] = ct['currency'], ct['currency_ko']
            params = {k: v for k, v in params.items() if v}
            # one pass of materials (no retries): only what the route names
            mat = Counter()
            for r in route:
                mat.update({'T01_magic_two_mods': {params['transmute']: 1, params['augment']: 1}, 'T02_essence_to_rare': {params.get('essence'): 1},
                            'T03_regal_to_rare': {params['regal']: 1},
                            'T04_exalt_fill_reserve': {params['exalt']: 1, 'Omen of Sinistral Exaltation' if reserve == 'suffix' else 'Omen of Dextral Exaltation': 0 if level == 'low' else 1},
                            'T05_desecrate_finish': {params['bone']: 1, f"Omen of {'Sinistral' if reserve == 'prefix' else 'Dextral'} Necromancy": 1, params.get('lord_omen'): 1,
                                                     'Omen of Abyssal Echoes': 1 if level in ('high', 'mirror') else 0},
                            'T06_crafted_finish': {params.get('crafted'): 1, f"Omen of {'Sinistral' if (ct or {}).get('side') == 'prefix' else 'Dextral'} Crystallisation": 1},
                            'T10_forgemark_repair': {params.get('mark'): 1}, 'T25_rune_first': {params.get('rune'): 1, "Artificer's Orb": 1}, 'T09_fracture_lock': {'Fracturing Orb': 1, "Hinekora's Lock": 1 if level == 'mirror' else 0}, 'T14_breach_quality': {'Essence of the Breach': .5, 'Omen of Sinistral Crystallisation': .5},
                            'T18_divine_sanctify': {'Divine Orb': 1},
                            'T17_quality_sockets': {"Artificer's Orb": 2 if two_h else 1}, 'T21_jewel': {params['transmute']: 1, params['augment']: 1, 'Regal Orb': 1, 'Exalted Orb': 1},
                            'T22_flask_charm': {"Glassblower's Bauble": 4, params['transmute']: 1, params['augment']: 1}}.get(r, {}))
            mat = {k: int(v) if v == int(v) else v for k, v in mat.items() if k and v}
            known = {k: round(price[k]['chaos'] * v, 3) for k, v in mat.items() if k in price}
            total = round(sum(known.values()), 1)
            # a magic item holds one prefix + one suffix; the essence's own group and rune-only lines cannot be on it yet
            buyable = [t for t in tg if t['source'] == 'normal' and not ('T02_essence_to_rare' in route and t.get('group') == e0['group'])]
            keep = [t['key'] for t in (next((t for t in buyable if t['side'] == s), None) for s in ('prefix', 'suffix')) if t]
            keep.sort(key=[t['key'] for t in tg].index)
            ilvls = [t['min_mod_level'] or 1 for t in tg]
            tops = [t.get('top_mod_level') or t['min_mod_level'] or 1 for t in tg]
            cur_need = {'low': 44, 'mid': 50, 'high': 70, 'mirror': 82}[level]
            start_il = max(ilvls + ([] if jew else [44] if flk else [cur_need]))
            groups = {c: {(t.get('group_by_class') or {}).get(c) or t.get('group') for t in tg if t['source'] == 'normal'} - {None} for c in cl}
            ck = json.dumps({k: sorted(v) for k, v in groups.items()})
            if ck not in cand_cache:
                cand_cache[ck] = candidates(cl, groups)
            bases, locked = cand_cache[ck]
            if not bases and cl[0] in TYPE:
                raise SystemExit(f'{rid}: no base can hold all targets')
            recipes.append({
                'id': rid, 'slot': slot, 'slot_ko': sko, 'purpose': purpose, 'purpose_ko': pko, 'level': level, 'level_ko': LEVEL_KO[level], 'applicable': True,
                'note': note or None, 'classes': cl, 'base_candidates': bases,
                'base_note': (f'이 옵션들이 다 붙을 수 없는 베이스 {locked}종은 뺐어요(원소 고정 지팡이 등). ' if locked else '') + '높은 레벨 순서일 뿐이에요. 고정 옵션과 기본 수치는 따로 비교하세요.' + (
                    f' 최소 아이템 레벨이 {start_il}이라, 그보다 높은 레벨의 베이스를 고르면 아이템 레벨도 그만큼 높아야 해요.' if any(b['base_level'] > start_il for b in bases) else '') if bases else None,
                'special_bases': [{'name': 'Trarthan Cannon', 'ko': datastore.ko_name('Trarthan Cannon'), 'why': '볼트를 못 쏘는 유탄 전용 베이스예요. 유탄 투사체 추가·유탄 재사용 옵션은 여기에만 붙고, 탄창 옵션은 안 붙어요.'}] if slot == 'crossbow' and purpose == 'grenade' else None,
                'start': {'rarity': 'Normal' if route[1 if route[0].startswith('T25') else 0] in ('T01_magic_two_mods', 'T21_jewel', 'T22_flask_charm') else 'Magic (핵심 2줄) 또는 Rare 반제품',
                          'item_level_min': start_il, 'item_level_ideal': max(tops + [82 if level in ('high', 'mirror') else 1]),
                          'keep_mods': keep if 'T24_buy_semi_finished' in route else [], 'must_be_open': f'{reserve} 1칸(마지막 {"훼손" if not ct else "훼손/제작"}용)' if not (flk or jew) else None,
                          'must_not_have': ['타락', '축성'] + ([] if flk or jew else ['원치 않는 분열 옵션', '제작 옵션(이 계획에서 쓸 경우)']),
                          'sockets': '없어도 됨(마지막에 장인의 오브)' if 'T17_quality_sockets' in route else '해당 없음'},
                'targets': tg, 'optional_targets': optional,
                'affix_plan': {'prefix': side['prefix'], 'suffix': side['suffix'], 'limit_each_side': lim, 'reserve_last': reserve if not (flk or jew) else None,
                               'reserve_fills': (dt or tg[-1])['key'] if not (flk or jew) else None},
                'params': params, 'route': route, 'route_steps': {str(k): v for k, v in rsteps.items()}, 'route_note': '희귀 반제품으로 시작하면 T02/T03은 건너뛰어요. T10은 꽝이 있을 때만 써요.' if 'T24_buy_semi_finished' in route else None,
                'alternative_routes': [] if flk else [
                    {'when': '다이아몬드(세 색 옵션이 다 붙는 주얼) 베이스가 필요하거나 실패한 주얼이 3개 이상 쌓였을 때', 'route': ['T30_three_to_one', 'T21_jewel']}] if jew else [
                    {'when': '꽝이 2줄 이상이고 분열의 오브를 안 썼을 때', 'route': ['T10_forgemark_repair', 'T05_desecrate_finish']}] + (
                    [{'when': '한 줄이 끝까지 안 나와서 확정 옵션으로 바꾸고 싶고 제작 칸이 비었을 때', 'route': ['T06_crafted_finish']}] if rare_ess and not ct else []) + (
                    [{'when': '상위 에센스로 시작했는데 완벽한 에센스/합금도 쓰고 싶을 때', 'route': ['T23_astrid_double_crafted']}] if cat in ('martial', 'caster', 'sceptre', 'armour') else [])
                    + ([{'when': '피 약병 전용 접미가 목표일 때', 'route': ['T11_bloodmark_finish'], 'item_level_min': 65, 'bloodmark_mods': [m['id'] for m in blood[c0]]}] if blood[c0] and level != 'low' and side['suffix'] < lim else [])
                    + ([{'when': '훼손 등급을 더 높이고 싶고 제작 칸이 비었을 때', 'route': ['T13_abyssal_mark']}] if level != 'low' and slot != 'trap' else [])
                    + method_routes(slot, cat, level, tg),
                'crafted_options': rare_ess if not ct else [], 'on_failure': 'templates.json의 recovery_table',
                'odds': None, 'odds_note': '미확인: 공식 가중치가 없어서 확률과 기대 횟수를 적지 않았어요.',
                'cost': {'materials_one_pass': mat, 'priced_chaos': known, 'one_pass_chaos': total, 'one_pass_divine': round(total / 23, 2),
                         'unpriced': sorted(k for k in mat if k not in price), 'excludes': '베이스 값, 재시도, 카오스 반복(T07/T08)', 'price_snapshot': '2026-12-28 00:12 UTC'},
                'buy_instead_if': '목표 필수 옵션이 다 붙은 완제품 값 ≤ 베이스 값 + 1회 재료비 × 정한 시도 횟수' + (
                    '. 저자본은 시도 3번을 넘기지 않기' if level == 'low' else ''),
                'stop_rule': {'low': '1회 재료비로 두 번 실패하면 완제품을 사요.', 'mid': '핵심 2줄이 지워지면 멈추고, 징표는 한 번만 써요.',
                              'high': '카오스·기폭제 한도를 시작 전에 적고, 넘으면 핵심이 분열된 베이스나 완제품을 사요.',
                              'mirror': '복제(칼란드라의 거울) 비용 + 수수료보다 예상 총액이 커지면 멈춰요. 축성 전에 복제 여부를 정해요.'}[level],
                'evidence': ev, 'evidence_generic': generic, 'evidence_adjacent': near, 'evidence_with_fixed_steps': bad, 'evidence_basis': basis,
                'evidence_note': {'real_craft': '1.0 이후 직접 만든 기록이 있어요.', 'author_guide': '글 가이드까지만 확인. 완성품 증명은 없어요.',
                                  'simulation': '계산기·시뮬레이터 자료뿐이에요.', 'theory': '예시·이론뿐이에요.',
                                  'none': '이 조합의 1.0.1 사례를 못 찾았어요. 옵션 데이터와 확인된 규칙으로 짠 설계안이에요.' + (' 같은 부위의 다른 옵션으로 만든 사례가 있어서 순서는 그걸 응용해요.' if near else ' 여러 부위에 쓰는 방식 자료는 있어요.' if generic else '')}[basis]})
            coverage.append((slot, purpose, level, basis if basis != 'none' else 'adjacent' if near else 'none'))
    recipes = [{k: v for k, v in x.items() if v not in (None, [], {})} for x in recipes]
    for x in recipes:
        for t in x.get('targets', []) + x.get('optional_targets', []):
            for k in [k for k, v in t.items() if v is None]:
                del t[k]
    dump('recipes.json', {'meta': {'game_patch': '1.0.1', 'schema': 'schema.json', 'count': len(recipes), 'status': '검토 전(앱에 넣지 않음)',
                                   'target_note': '목표 등급은 저자본=옵션 레벨 35 이상, 중자본=50 이상(최소 옵션 레벨과 맞춤), 고자본=1~2등급, 미러급=1등급으로 나눈 제 제안이에요.',
                                   'level_note': '가격 경계는 prices.json의 budget_levels(제안)를 보세요.'}, 'recipes': recipes}, rows=('recipes',))
    cov = OrderedDict()
    for s, p, l, b in coverage:
        cov.setdefault(s, OrderedDict()).setdefault(p, {})[l] = b
    dump('coverage.json', {'legend': {'real_craft': '실제 제작', 'author_guide': '글 가이드', 'simulation': '계산기', 'theory': '이론', 'none': '사례 없음(설계안)', 'n/a': '해당 없음'},
                           'by_level': {l: dict(Counter(b for _s, _p, x, b in coverage if x == l)) for l in LEVELS}, 'slots': cov})
    un, bl, gaps, conf = {}, {}, [], []
    for f in sorted((src / 'cases').glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        for x in d.get('unread', []):
            un.setdefault(x.get('url'), x)
        for x in d.get('blocked', []):
            bl.setdefault(x.get('site'), x)
        gaps += [{'file': f.stem, 'gap': g} for g in d.get('gaps', [])]
        conf += [dict(x, file=f.stem) for x in d.get('rule_conflicts', []) if isinstance(x, dict)]
    dump('not_covered.json', {'unread': list(un.values()), 'blocked_sites': list(bl.values()), 'gaps': gaps, 'rule_conflicts_found_on_web': conf}, rows=('unread', 'blocked_sites', 'gaps', 'rule_conflicts_found_on_web'))
    print('mods', len(mods_out), 'cases', len(cases), 'recipes', len(recipes), 'stale', len(stale), Counter(x['kind'] for x in stale))
    print(json.dumps({l: dict(Counter(b for _s, _p, x, b in coverage if x == l)) for l in LEVELS}, ensure_ascii=False))
    unp = Counter(k for r in recipes if r['applicable'] for k in r['cost']['unpriced'])
    print('unpriced', unp)
    noko = {m for m, v in mods_out.items() if any(re.search('[A-Za-z]{4,}', x) for x in v['ko'])}
    print('no korean', len(noko), list(noko)[:8])


if __name__ == '__main__':
    main()
