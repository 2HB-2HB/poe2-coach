"""Round 6 step checker: an item with real modifiers (ids, groups, sides, modifier levels from data/mod_groups.json = PoB2 1.0.1 data).

Every permission that is not plain game text is a named RULE with where it comes from. A run can be told to distrust rules:
  strict  = only game text, official notes and independent write-ups (no video);  trust = the video captions are believed too.
The rules were written down before the 15 methods were run and are not adjusted to make one pass.
No odds: when a wanted modifier is legal it is taken now and then on purpose, so that every branch gets visited."""
import json
import re
from pathlib import Path

G = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'mod_groups.json').read_text(encoding='utf-8'))
MODS, CLASSES = G['mods'], G['classes']
FLOOR = {'transmute': {'Greater': 44, 'Perfect': 70}, 'augment': {'Greater': 44, 'Perfect': 70}, 'regal': {'Greater': 35, 'Perfect': 50},
         'exalt': {'Greater': 35, 'Perfect': 50}, 'chaos': {'Greater': 35, 'Perfect': 50}, 'mark': {'Basic': 0, 'Greater': 35, 'Perfect': 50}, 'bone': {'Ancient': 40}}
GC, PT, DC = 'https://gamingcy.com/blog/poe-2-forgemark-bloodmark-crafting-guide', 'https://poe2tools.net/en/guides/forgemarks/', 'https://gall.dcinside.com/mgallery/board/view/?id=pathofexile&no='
PX, CC = 'https://poexile.com/factions/guide/reforging', 'https://conquestcapped.com/guides/path-of-exile-2/desecration-crafting/'
GG = 'games.gg 2026-12-23 (증거 없는 글 하나)'
RULES = {   # id: (basis, what it allows, sources other than videos for, sources against)
    # independent = written up by someone other than the authors of the videos read in this round (their own guides are not counted); video = captions only; disputed = sources disagree; contradicted = a write-up reports the opposite
    'mark_on_desecrated': ('independent', '훼손 옵션에 제련의 징표를 찍을 수 있고, 그 뒤 다시 훼손할 수 있음', [DC + '1344269'], []),
    'bone_can_take_mark': ('independent', '꽉 찬 쪽에 뼈를 쓰면 찍어 둔 징표가 지워질 수 있음', [PT, PX, DC + '1344269'], []),
    'crafted_same_side': ('independent', '붙을 쪽이 꽉 찼으면 완벽한 에센스·합금은 그 쪽에서 지움', [DC + '1344456', 'https://unstoppablepoe.com/en/guides/craft-amulets/'], []),
    'crafted_clears_desecrated': ('independent', '훼손 옵션이 지워지면 다시 훼손할 수 있음', [DC + '1344456', 'https://unstoppablepoe.com/en/guides/craft-amulets/'], []),
    'crystal_other_side': ('independent', '결정화의 징조는 지우는 쪽만 정함. 새 줄은 반대쪽 빈칸에 붙을 수 있음', [DC + '1341314', DC + '1346676'], []),
    'bone_takes_abyss_mark': ('independent', '뼈가 심연 군주의 표식 자리를 가져감', [CC], []),
    'breach_on_fractured': ('independent', '분열의 오브로 잠근 목걸이에도 균열의 에센스가 들어감', ['https://mobalytics.gg/poe-2/guides/4-spells-spirit-amulet-crafting-guide'], []),
    'astrid_two_crafted': ('independent', '아스트리드의 창의성 룬이 있으면 제작 옵션 2개', [DC + '1342519'], []),
    'upgrade_mark_on_essence': ('independent', '등급 상승 징표를 상위 에센스 옵션에 찍고, 그 제작 칸이 비워짐', ['https://gall.dcinside.com/mgallery/board/view/?id=poe2&no=471756'], []),
    'upgrade_past_item_level': ('independent', '등급 상승으로 아이템 레벨보다 높은 등급이 될 수 있음', [PX + ' (다른 제작자의 영상을 옮긴 글)'], []),
    'crafted_past_item_level': ('independent', '에센스·합금 옵션의 레벨이 아이템 레벨보다 높아도 붙음 (글은 장갑 합금 사례 하나)', [DC + '1339354'], []),
    'mark_on_magic': ('disputed', '마법 아이템에 제련의 징표', [PT, PX, DC + '1342567'], ['https://raiddex.com/en/path-of-exile-2/guides/forgemarks', GC]),
    'bloodmark_on_magic': ('disputed', '마법 아이템에 피의 징표', [], [GC]),
    'orb_after_mark': ('disputed', '징표를 찍은 채로 분열의 오브를 쓰고(징표도 네 줄에 들어감) 그 뒤 재련', [GG], [GC]),
    'reforge_with_fracture': ('disputed', '징표를 먼저 찍었으면 그 뒤 분열 옵션이 생겨도 재련됨', [GG], [GC]),
    'annul_spares_mark': ('contradicted', '소멸의 오브가 찍어 둔 징표를 지우지 않음', [], [PX + ' (소멸의 오브에 징표가 지워졌다는 유저 보고)']),
    'breach_eats_mark': ('video', '균열의 에센스가 찍어 둔 징표를 지우고 들어감', [], []),
    'whittle_revealed_desecrated': ('video', '절사가 공개된 훼손 옵션도 옵션 레벨대로 지움', [], []),
    'upgrade_mark_on_desecrated': ('video', '등급 상승 징표를 공개된 훼손 옵션에 찍음', [], []),
}
DISTRUST = [r for r, x in RULES.items() if x[0] != 'independent']


class Refused(Exception):
    """the game would not allow this step, or it needs a rule this run does not trust"""


class Stop(Exception):
    """the plan itself says: stop here, next base"""


class Item:
    def __init__(self, cls, ilvl, rng, distrust=(), rarity='Magic'):
        self.cls, self.c, self.ilvl, self.rng, self.distrust, self.rarity = cls, CLASSES[cls], ilvl, rng, set(distrust), rarity
        self.mods, self.used, self.log, self.issues, self.limit, self.reforged, self.corrupted = [], set(), [], [], 1, False, False
        self.pool = {k.split('|')[0]: [i for i in v] for k, v in self.c['pool'].items()}
        self.pside = {k.split('|')[0]: k.split('|')[1] for k in self.c['pool']}

    # -- facts
    def rule(self, r):
        self.used.add(r)
        if r in self.distrust:
            raise Refused(f'rule:{r}')

    def believes(self, r):
        self.used.add(r)
        return r not in self.distrust

    def lim(self):
        return 1 if self.rarity == 'Magic' else 3

    def on(self, side):
        return [m for m in self.mods if m['side'] == side]

    def room(self, side):
        return self.lim() - len(self.on(side))

    def free(self, side=None):
        return [m for m in self.mods if not m['frac'] and side in (None, m['side'])]

    def n(self, k):
        return sum(bool(m[k]) for m in self.mods)

    def groups(self):
        """types that cannot appear again. A closed replacing mark frees its type (it can come back); a line under an UPGRADING mark is kept as
        the same type here: that it would allow a second copy is only said in a theory video (SSL4SH2sCEU), so no run believes it"""
        return {m['group'] for m in self.mods if m['mark'] in (None, 'up') and m['group']}

    def has(self, *groups):
        return any(m['group'] in groups and not m['mark'] for m in self.mods)

    def get(self, *groups):
        return next(m for m in self.mods if m['group'] in groups and not m['mark'])

    # -- low level
    def do(self, what, need=None):
        if self.corrupted:
            raise Refused(f'{what}: corrupted')
        if need and self.rarity != need:
            raise Refused(f'{what}: item is {self.rarity}, needs {need}')
        self.log.append(what)

    def put(self, id_, side, group, level, **k):
        if self.room(side) < 1:
            raise Refused(f'no open {side}')
        if group and group in self.groups():
            raise Refused(f'group {group} is already on the item')
        m = dict(id=id_, side=side, group=group, level=level, frac=False, craft=False, des=False, hidden=False, mark=None, key=False, abyss=False)
        m.update(k)
        self.mods.append(m)
        return m

    def cand(self, sides, floor=0, only=None):
        """legal new modifiers: level window, sides with room, groups not on the item; the 'whole family below the floor' exception included"""
        have = self.groups()
        out = []
        for g, ids in self.pool.items():
            if self.pside[g] not in sides or g in have or (only and g not in only):
                continue
            ok = [i for i in ids if MODS[i]['level'] <= self.ilvl]
            hi = [i for i in ok if MODS[i]['level'] >= floor]
            out += hi or ok[:1]
        return out

    def roll(self, sides, floor, want=(), top=0, **k):
        sides = [s for s in sides if self.room(s) > 0]
        if floor > self.ilvl:
            raise Refused(f'currency needs item level {floor}')
        c = self.cand(sides, floor)
        if not c:
            raise Refused('no modifier can be added')
        w = [i for i in c if MODS[i]['group'] in want and MODS[i]['level'] >= top]
        i = self.rng.choice(w) if w and self.rng.random() < .25 else self.rng.choice(c)
        x = MODS[i]
        return self.put(i, x['side'], x['group'], x['level'], **k)

    def drop(self, pool, what, may=()):
        """remove one at random; `may` = the lines the written step admits it can cost ('any' = says so for all)"""
        if not pool:
            raise Refused(f'{what}: nothing it may remove')
        m = self.rng.choice(pool)
        self.mods.remove(m)
        if m['key'] and may != 'any':
            self.issues.append(('undeclared_loss', what, m['group'] or m['id']))
        return m

    # -- currency
    def buy(self, group, top=0, side_junk=None, frac=False):
        c = [i for i in self.pool.get(group, []) if top <= MODS[i]['level'] <= self.ilvl]
        if not c:
            raise Refused(f'{group} of level {top}+ cannot be on this base at item level {self.ilvl}')
        x = MODS[self.rng.choice(c)]
        m = self.put(next(i for i in c if MODS[i] is x), x['side'], group, x['level'], key=True, frac=frac)
        return m

    def orb(self, kind, grade='', sides=('prefix', 'suffix'), want=(), top=0, erase=None, whittle=False, may=(), count=1):
        """regal / augment / exalt / chaos; sides = what the exaltation omen leaves; erase / whittle = chaos omens"""
        self.do(kind, 'Magic' if kind in ('regal', 'augment', 'transmute') else 'Rare')
        if kind == 'regal':
            self.rarity = 'Rare'
        fl = FLOOR[kind].get(grade, 0)
        out = []
        if kind == 'chaos':
            p = self.free(erase)
            if whittle:
                known = [m for m in p if not m['mark']]
                if not known:
                    raise Refused('whittling: nothing to remove')
                low = min(1 if m['hidden'] else m['level'] or 0 for m in known)
                p = [m for m in known if (1 if m['hidden'] else m['level'] or 0) == low]
                if any(m['des'] and not m['hidden'] for m in known):
                    self.rule('whittle_revealed_desecrated')
            out.append(self.drop(p, 'whittling' if whittle else 'chaos', may))
        for _ in range(count):
            out.append(self.roll(sides, fl, want, top))
        return out if kind == 'chaos' else out[0] if count == 1 else out

    def annul(self, side=None, may=(), light=False):
        self.do('annul')
        p = [m for m in self.free(side) if not light or m['des']]
        if any(m['mark'] for m in p) and self.believes('annul_spares_mark'):
            p = [m for m in p if not m['mark']]
        return self.drop(p, 'annul', may)

    def essence(self, name, crystal=None, may=(), side=None):
        """Greater essence on a magic item, or Perfect / corrupted essence / alloy on a rare one"""
        e = next((x for x in self.c['crafted'] if x['name'] == name), None)
        if name == 'Essence of the Abyss':
            e = {'name': name, 'side': None, 'group': 'AbyssMark', 'mod_level': 1, 'kind': 'corrupted'}
        if not e:
            raise Refused(f'{name} does nothing on {self.cls}')
        magic = name.startswith(('Lesser', 'Greater')) or e.get('kind') == 'magic_essence'
        self.do('essence', 'Magic' if magic else 'Rare')
        if self.n('craft') >= self.limit:
            raise Refused('second crafted modifier')
        g = {'Celestial Alloy': 'IncreasedMana' if self.cls in ('staff', 'wand') else 'LocalAccuracyRating', 'Transcendent Alloy': 'IncreasedCastSpeed' if self.cls in ('staff', 'wand', 'focus') else None}.get(name) or e['group'] or name
        if g in self.groups():
            raise Refused(f'{name}: the item already has {g}')
        if (e['mod_level'] or 0) > self.ilvl:
            self.rule('crafted_past_item_level')
        if magic:
            self.rarity = 'Rare'
            return self.put(name, e['side'], g, e['mod_level'], craft=True)
        full = e['side'] and self.room(e['side']) < 1
        if crystal:
            p = self.free(crystal)
            if full and crystal != e['side']:
                raise Refused(f'{name}: its side is full and the omen protects it')
        elif full:
            self.rule('crafted_same_side')
            p = self.free(e['side'])
        else:
            p = self.free()
        if name == 'Essence of the Breach' and any(m['frac'] for m in self.mods):
            self.rule('breach_on_fractured')
        if name == 'Essence of the Breach' and any(m['mark'] for m in p):
            self.rule('breach_eats_mark')
        x = self.drop(p, name, may)
        if x['des']:
            self.rule('crafted_clears_desecrated')
        s = e['side'] or self.rng.choice([z for z in ('prefix', 'suffix') if self.room(z)])
        if s != x['side']:
            self.rule('crystal_other_side')
        return self.put(name, s, g, e['mod_level'], craft=True, frac=name == 'Essence of the Breach', abyss=name == 'Essence of the Abyss')

    def astrid(self):
        self.do('socket')
        self.rule('astrid_two_crafted')
        if self.cls in ('ring', 'amulet', 'belt', 'quiver', 'ruby', 'emerald', 'sapphire'):
            raise Refused('no augment socket')
        self.limit = 2

    def bone(self, kind='Preserved', side=None, may=()):
        self.do('bone', 'Rare')
        if self.n('des'):
            raise Refused('second desecrated modifier')
        if kind == 'Gnawed' and self.ilvl > 64:
            raise Refused('gnawed bone above item level 64')
        ab = [m for m in self.mods if m['abyss']]
        if ab:
            self.rule('bone_takes_abyss_mark')
            side = ab[0]['side']
            self.mods.remove(ab[0])
        else:
            if side is None:
                o = [s for s in ('prefix', 'suffix') if self.room(s) > 0]
                if not o:
                    x = self.drop(self.free(), 'bone', may)
                    side = x['side']
                else:
                    side = self.rng.choice(o)
            elif self.room(side) < 1:
                p = self.free(side)
                if any(m['mark'] for m in p):
                    self.rule('bone_can_take_mark')
                self.drop(p, 'bone', may)
        self.floor = FLOOR['bone'].get(kind, 0)
        return self.put('?', side, None, 1, des=True, hidden=True)

    def reveal(self, want=(), top=0, worst=False, block=()):
        m = next((m for m in self.mods if m['hidden']), None)
        if not m:
            raise Refused('nothing to reveal')
        self.do('reveal')
        self.mods.remove(m)
        have = self.groups()
        c = self.cand([m['side']], self.floor) + [i for i in self.c['desecrated'] if MODS[i]['side'] == m['side'] and MODS[i]['level'] <= self.ilvl and MODS[i]['group'] not in have]
        three = self.rng.sample(c, min(3, len(c)))
        w = [i for i in c if MODS[i]['group'] in want and MODS[i]['level'] >= top]
        if w and self.rng.random() < .2:
            three[0] = self.rng.choice(w)
        hit = [i for i in three if i in w]
        b = [i for i in three if MODS[i]['group'] in block]
        i = hit[0] if hit else b[0] if b else min(three, key=lambda i: MODS[i]['level']) if worst else three[0]
        x = MODS[i]
        return self.put(i, x['side'], x['group'], x['level'], des=True, key=bool(hit)), bool(hit)

    def mark(self, m, grade='Greater', kind='forge'):
        self.do('mark')
        if self.rarity == 'Normal' or m not in self.mods:
            raise Refused('nothing to mark')
        if self.n('frac'):
            raise Refused('mark on an item with a fractured modifier')
        if self.reforged:
            raise Refused('already reforged')
        if m['hidden']:
            raise Refused('mark on an unrevealed modifier')
        if m['mark']:
            raise Refused('already marked')
        if kind == 'blood':
            if m['side'] != 'suffix' or any(x['mark'] == 'blood' for x in self.mods):
                raise Refused('one bloodmark, suffix only')
            if self.ilvl < 65 or not self.c['bloodmark']:
                raise Refused('no bloodmark modifier can appear')
        if kind == 'forge' and grade == 'Basic' and self.ilvl > 64:
            raise Refused('basic mark above item level 64')
        if kind == 'forge' and FLOOR['mark'].get(grade, 0) > self.ilvl:
            raise Refused('mark grade above item level')
        if self.rarity == 'Magic':
            self.rule('bloodmark_on_magic' if kind == 'blood' else 'mark_on_magic')
        if m['des']:
            self.rule('upgrade_mark_on_desecrated' if kind == 'up' else 'mark_on_desecrated')
        if kind == 'up':
            if self.ilvl > 35:
                raise Refused('upgrading mark above item level 35')
            ids = self.pool.get(m['group'], [])
            if m['craft']:
                self.rule('upgrade_mark_on_essence')
            higher = [i for i in ids if MODS[i]['level'] > m['level']]
            if not higher:
                raise Refused('top tier (or no tiers) cannot be upgraded')
            m['next'] = min(higher, key=lambda i: MODS[i]['level'])
        elif m['key']:
            self.issues.append(('marked_a_wanted_line', m['group'], ''))
        m.update(mark=kind, grade=grade, des=False, craft=False, key=kind == 'up')

    def divine(self):
        self.do('divine')

    def fracture(self):
        """-> the fractured line"""
        self.do('fracture', 'Rare')
        if self.n('frac'):
            raise Refused('fracturing orb on an item that has a fractured modifier')
        p = [m for m in self.mods if not m['des']]
        if any(m['mark'] for m in p):
            self.rule('orb_after_mark')
        if len(p) < 4:
            raise Refused(f'fracturing orb needs 4 modifiers, has {len(p)}')
        if len(p) > 4:
            self.issues.append(('fracture_with_more_than_4', len(p), ''))
        m = self.rng.choice(p)
        m['frac'] = True
        return m

    def reforge(self, want=(), top=0):
        ms = [m for m in self.mods if m['mark']]
        self.do('reforge')
        if not ms:
            raise Refused('reforge without a mark')
        if self.reforged:
            raise Refused('second reforge')
        if self.n('frac'):
            self.rule('reforge_with_fracture')
        self.reforged = True
        self.mods = [m for m in self.mods if not m['mark']]
        out = []
        for m in ms:
            if m['mark'] == 'blood':
                out.append(self.put(self.rng.choice(self.c['bloodmark']), 'suffix', 'Bloodmark', 65, frac=True))
            elif m['mark'] == 'up':
                x = MODS[m['next']]
                if x['level'] > self.ilvl:
                    self.rule('upgrade_past_item_level')
                out.append(self.put(m['next'], x['side'], x['group'], x['level'], frac=True, key=True))
            else:
                out.append(self.roll([m['side']], FLOOR['mark'][m['grade']], want, top, frac=True))
        return out

    def flux(self, to='ChaosResistance'):
        self.do('flux')
        r = ('FireResistance', 'ColdResistance', 'LightningResistance', 'ChaosResistance')
        c = [m for m in self.mods if m['group'] in r and m['group'] != to and not m['frac'] and not m['mark']]
        if to == 'ChaosResistance':
            c = [m for m in c if m['group'] != 'ChaosResistance']
        if not c or self.has(to):
            raise Refused('flux has no resistance to change')
        if len(c) > 1:
            self.issues.append(('flux_with_two_resistances', len(c), ''))
        m = self.rng.choice(c)
        i = min(self.pool[to], key=lambda i: abs(MODS[i]['level'] - m['level']))
        m.update(id=i, group=to, level=MODS[i]['level'])
        return m


def text(m):
    return re.sub(r'\s+', ' ', ' / '.join(MODS[m['id']]['en'])) if m['id'] in MODS else m['id']
