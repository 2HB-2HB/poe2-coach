"""Test 2: walk every route step by step on a simulated item and stop at the first thing the game would refuse.

PoB2 has nothing about crafting steps, so the rules come from data/rules.json (official text, game text, player reports; see `status` there).
No odds are used or produced: a "run" only picks outcomes at random so that every branch gets visited.

    python tests/step_sim.py [--runs 40] [--out tests/results_steps.json]

What a template step does is read from templates.json (`op`, `uses`, `omens`); parameters come from the recipe.
"""
import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

D = Path(__file__).resolve().parents[1] / 'data'
MIN = {'transmute': {'Greater': 44, 'Perfect': 70}, 'augment': {'Greater': 44, 'Perfect': 70}, 'regal': {'Greater': 35, 'Perfect': 50},
       'exalt': {'Greater': 35, 'Perfect': 50}, 'chaos': {'Greater': 35, 'Perfect': 50}, 'mark': {'Greater': 35, 'Perfect': 50}, 'bone': {'Ancient': 40}}
MARK_GRADE = {'Crimson Iron': 'Basic', 'Scarlet Hide': 'Basic', 'Vermilion Gold': 'Basic', 'Sanguine Iron': 'Greater', 'Incurable Hide': 'Greater', 'Auric Gold': 'Greater',
              'Sovereign Iron': 'Perfect', 'Undying Hide': 'Perfect', 'Eternal Gold': 'Perfect'}
MARK_SLOT = {'Iron': 'weapon', 'Hide': 'armour', 'Gold': 'jewellery'}
CAT = {**{s: 'weapon' for s in ('bow', 'crossbow', 'trap', 'dagger', 'one_hand_sword', 'two_hand_sword', 'one_hand_mace', 'two_hand_mace', 'spear', 'quarterstaff', 'talisman',
                                'wand', 'staff', 'sceptre', 'quiver')},
       **{s: 'armour' for s in ('body_armour', 'helmet', 'gloves', 'boots', 'shield', 'focus')}, 'ring': 'jewellery', 'amulet': 'jewellery', 'belt': 'belt', 'jewel': 'jewel'}
BONE = {'Jawbone': {'weapon'}, 'Rib': {'armour'}, 'Collarbone': {'jewellery', 'belt'}, 'Cranium': {'jewel'}}


class Refused(Exception):
    """the game would not allow this step"""


class Stop(Exception):
    """the plan itself says to stop or start over here"""


def grade(cur):
    return cur.split(' ')[0] if cur and cur.split(' ')[0] in ('Greater', 'Perfect', 'Ancient', 'Gnawed') else MARK_GRADE.get(cur, '')


class Item:
    def __init__(self, r, rng):
        self.r, self.rng = r, rng
        self.slot, self.cat = r['slot'], CAT.get(r['slot'], r['slot'])
        self.ilvl, self.rarity = r['start']['item_level_min'], 'Normal'
        self.mods, self.log = [], []
        self.corrupted = self.sanctified = self.reforged = False
        self.crafted_limit, self.lock, self.quality, self.sockets = 1, False, 0, 0
        self.runes = set()

    # -- facts
    def lim(self):
        return {'Normal': 0, 'Magic': 1, 'Rare': 2 if self.cat == 'jewel' else 3}[self.rarity]

    def on(self, side):
        return [m for m in self.mods if m['side'] == side]

    def open(self, side=None):
        return [s for s in ('prefix', 'suffix') if (side in (None, s)) and len(self.on(s)) < self.lim()]

    def removable(self, side=None, only=None):
        return [m for m in self.mods if not m['frac'] and side in (None, m['side']) and (only is None or only(m))]

    def n(self, k):
        return sum(bool(m[k]) for m in self.mods)

    def wanted(self):
        return {m['want'] for m in self.mods if m['want'] is not None}

    # -- helpers
    def use(self, what, rarity=None):
        if self.corrupted:
            raise Refused(f'{what}: item is corrupted')
        if self.sanctified:
            raise Refused(f'{what}: item is sanctified')
        if rarity and self.rarity not in rarity:
            raise Refused(f'{what}: item is {self.rarity}, needs {"/".join(rarity)}')
        if self.lock and self.lock != 'fresh' and what not in ('divine', 'sanctify', 'exalt', 'chaos', 'annul', 'bone', 'fracture', 'vaal', 'essence'):
            self.log.append('lock_wasted')
            raise Refused(f"{what}: Hinekora's Lock is used up by a step with a known result")
        self.lock = False
        self.log.append(what)

    def add(self, side=None, floor=0, src='normal', want=None, luck=None, **flags):
        """one new modifier; luck decides whether it is a wanted one"""
        sides = self.open(side)
        if not sides:
            raise Refused(f'no open {side or "affix"} for a new modifier')
        got = None
        if want is None:
            cand = [i for i, t in enumerate(self.r['targets']) if t['side'] in sides and i not in self.wanted() and self.can(t, floor, src)
                    and t.get('group') not in {m['group'] for m in self.mods if m['group']}]
            if cand and (luck if luck is not None else self.rng.random() < .5):
                got = self.rng.choice(cand)
        else:
            got = want
        if floor > self.ilvl:
            raise Refused(f'currency needs modifier level {floor}, the plan allows item level {self.ilvl}')
        s = self.r['targets'][got]['side'] if got is not None else self.rng.choice(sides)
        if s not in sides:
            raise Refused(f'no open {s} for {self.r["targets"][got]["key"]}')
        m = dict(want=got, side=s, group=self.r['targets'][got].get('group') if got is not None else None, frac=False, craft=False, des=False, hidden=False, mark=None, filler=False)
        m.update(flags)
        self.mods.append(m)
        return m

    def can(self, t, floor, src):
        """may this currency add an accepted tier of the target at this item level"""
        if t['source'] == 'crafted' or (t['source'] == 'desecrated' and src != 'bone'):
            return False
        if t['source'] == 'rune_unlocked' and t['rune'] not in self.runes:
            return False
        if t['source'] == 'desecrated':
            return t['min_mod_level'] <= self.ilvl
        lv = t['_levels']
        ok = [x for x in lv['accept'] if x <= self.ilvl]
        if not ok:
            return False
        if lv['all'] and max(x for x in lv['all'] if x <= self.ilvl) < floor:
            return True                                              # the whole family is below the floor: exception in the game text
        return any(x >= floor for x in ok)

    def drop(self, pool, what):
        if not pool:
            raise Refused(f'{what}: nothing it may remove')
        m = self.rng.choice(pool)
        self.mods.remove(m)
        return m


def side_of(omens, words):
    """side named by the omen for this step; '또는' (or) = the player's choice"""
    s = [o for o in omens if any(w in o for w in words)]
    t = ' '.join(s)
    return ('prefix' if 'Sinistral' in t else None, 'suffix' if 'Dextral' in t else None) if s else (None, None)


class Runner:
    """follows one recipe route; `luck`=True takes the wanted outcome whenever one exists"""

    def __init__(self, r, T, rng, luck=None):
        self.r, self.T, self.rng, self.luck = r, T, rng, luck
        self.it = Item(r, rng)
        self.p = r['params']
        self.issues, self.fail_refs, self.risks = [], [], []       # risks = losses the step itself warns about (can_lose)
        self.reserve, self.bought = r['affix_plan'].get('reserve_last'), False
        self.merged = False

    def cur(self, step, i=0):
        u = step['uses'][i] if len(step['uses']) > i else ''
        m = re.fullmatch(r'\{(\w+)\}', u)
        if m:
            if m[1] not in self.p:
                raise Refused(f'recipe has no value for {u}')
            return self.p[m[1]]
        return u

    def lucky(self):
        return True if self.luck else None

    def junk(self, side=None):
        return [m for m in self.it.removable(side) if m['want'] is None and not m['mark']]

    def protect(self, removed, step, what):
        """a wanted modifier went away: the step must have said so"""
        if removed['want'] is not None and step['can_lose'] == '없음':
            self.issues.append(('undeclared_loss', what))

    def run(self, route, start=None):
        self.main = start is None
        if start:
            start(self)
        for k, tid in enumerate(route):
            self.k, self.route, self.tid = k, route, tid
            extra = (self.r.get('route_steps') or {}).get(str(k), {}) if self.main else {}
            for s in self.T[tid]['steps']:
                self.step = s
                if s['n'] not in extra.get('only_steps', [s['n']]):
                    continue
                if s['n'] == extra.get('preview_step'):
                    self.op_lock(s)
                op = s.get('op')
                if not op:
                    raise Refused(f'{tid} step {s["n"]} has no op')
                getattr(self, 'op_' + op)(s)
        return self.it

    # ---- operations named in templates.json
    def op_decide(self, s):
        pass

    def op_transmute(self, s):
        c = self.cur(s)
        self.it.use('transmute', ('Normal',))
        self.it.rarity = 'Magic'
        self.it.add(None, MIN['transmute'].get(grade(c), 0), luck=self.lucky())

    def op_augment(self, s):
        self.it.use('augment', ('Magic',))
        c = next((self.p[u.strip('{}')] if u.startswith('{') else u for u in s['uses'] if 'augment' in u.lower()), '')
        self.it.add(None, MIN['augment'].get(grade(c), 0), luck=self.lucky())

    def op_magic_loop(self, s):
        for _ in range(6):
            miss = [i for i, t in enumerate(self.r['targets']) if i not in self.it.wanted()]
            can = {t['side'] for i, t in enumerate(self.r['targets']) if i in miss and self.it.can(t, MIN['augment'].get(grade(self.p['augment']), 0), 'normal')}
            bad = [m for m in self.it.mods if m['want'] is None and m['side'] in can]
            if self.p.get('augment', '').startswith('Perfect') is False or not bad:
                return
            self.it.use('annul', ('Magic',))
            self.it.drop(self.it.removable(), 'annul')
            while len(self.it.mods) < 2:
                self.it.use('augment', ('Magic',))
                self.it.add(None, MIN['augment'].get(grade(self.p['augment']), 0), luck=self.lucky())

    def op_buy(self, s):
        """the recipe names what the bought magic item must keep"""
        if self.it.runes or self.it.mods:
            raise Refused('the base is bought after work was already done on an item')
        self.it.rarity, self.bought = 'Magic', True
        keep = self.r['start'].get('keep_mods', [])
        for key in keep[:2]:
            i = next(i for i, t in enumerate(self.r['targets']) if t['key'] == key)
            if self.r['targets'][i]['source'] == 'rune_unlocked' and self.r['targets'][i]['rune'] not in self.it.runes:
                raise Refused(f'bought magic base cannot already have {key} before the rune is in')
            self.it.add(want=i)
        while len(self.it.mods) < 2:
            self.it.add(luck=False)

    def op_magic_essence(self, s):
        e = self.cur(s)
        self.it.use('essence', ('Magic',))
        if self.it.n('craft') >= self.it.crafted_limit:
            raise Refused('second crafted modifier')
        i = next((i for i, t in enumerate(self.r['targets']) if t.get('group') == self.p.get('_essence_group')), None)
        if i in self.it.wanted() and i is not None and not self.bought:          # rolled by luck: on_fail sends us to a regal orb
            self.it.log.pop()
            return self.op_regal({**s, 'uses': ['{regal}']})
        if i is None:
            i = next((i for i, t in enumerate(self.r['targets']) if t['key'] == '%' and e.endswith('Enhancement')), None)
        if i is None:
            raise Refused(f'{e} gives none of the targets')
        if i in self.it.wanted():
            raise Refused(f'{e}: the item already has a modifier of that group')
        self.it.rarity = 'Rare'
        self.it.add(want=i, craft=True)

    def op_regal(self, s):
        if self.merged and self.it.rarity == 'Rare':
            return
        self.it.use('regal', ('Magic',))
        self.it.rarity = 'Rare'
        self.it.add(None, MIN['regal'].get(grade(self.cur(s) if '{regal}' in s['uses'] else s['uses'][0]), 0), luck=self.lucky())

    def fill_to(self):
        """how many modifiers this T04 may fill up to (route_steps can say so)"""
        return (self.r.get('route_steps') or {}).get(str(self.k), {}).get('fill_to_mods', 99) if self.main else 99

    def op_reserve(self, s):
        if self.reserve and not self.it.open(self.reserve) and self.it.open():
            self.reserve = self.it.open()[0]                       # full already: keep one on the other side

    def op_exalt_fill(self, s):
        c = self.cur(s)
        while len(self.it.mods) < self.fill_to():
            free = [x for x in ('prefix', 'suffix') for _ in range(self.it.lim() - len(self.it.on(x)))]
            if self.reserve in free and self.reserve_open():
                free.remove(self.reserve)
            if not free:
                return
            self.it.use('exalt', ('Rare',))
            side = next((x for x in free if any(t['side'] == x and i not in self.it.wanted() for i, t in enumerate(self.r['targets']))), free[0])
            m = self.it.add(side, MIN['exalt'].get(grade(c), 0), luck=self.lucky())
            if m['want'] is None:
                self.check_fail(s)

    def reserve_open(self):
        return any(x.startswith(('T05', 'T06', 'T13')) for x in self.route[self.k:]) or any(x.startswith(('T05', 'T06')) for x in self.route[self.k + 1:])

    def op_desecrate_side(self, s):
        need = next((t['side'] for t in self.r['targets'] if t['source'] == 'desecrated'), None)
        self.no_bone = False
        self.bone_side = next((x for x in ([need] if need else [self.reserve, 'prefix', 'suffix']) if x and self.it.open(x)), None)
        if not self.bone_side:
            side = next((x for x in ([need] if need else [self.reserve, 'prefix', 'suffix']) if x and self.junk(x)), None)
            if side:                                               # full with a junk line: clear it first
                self.it.use('annul')
                if self.it.drop(self.it.removable(side), 'annul')['want'] is not None:
                    self.risks.append(('annul before the bone may take a wanted line of that side', self.tid))
                self.bone_side = side
            else:
                self.no_bone = True
                if need and need not in [self.r['targets'][i]['side'] for i in self.it.wanted() if self.r['targets'][i]['source'] == 'desecrated']:
                    self.issues.append(('no_room_for_the_desecrated_target', self.tid))
        if self.p.get('lord_omen') and (self.it.cat == 'armour' or self.r['slot'] == 'sceptre'):
            raise Refused('lord omen does not work on armour/sceptre')

    def op_desecrate(self, s):
        if getattr(self, 'no_bone', False):
            return
        b = self.cur(s)
        self.it.use('bone', ('Rare',))
        kind = b.split(' ')[-1]
        if self.it.cat not in BONE.get(kind, ()):
            raise Refused(f'{b} does not fit {self.r["slot"]}')
        if b.startswith('Gnawed') and self.it.ilvl > 64:
            raise Refused('gnawed bone above item level 64')
        if self.it.n('des'):
            raise Refused('second desecrated modifier')
        side = getattr(self, 'bone_side', None) or self.reserve or 'prefix'
        if not self.it.open(side):
            x = self.it.drop(self.it.removable(side), 'bone on a full side')
            self.protect(x, s, 'bone on a full side')
            if x['want'] is not None:
                self.issues.append(('wanted_lost_to_bone', self.tid))
        self.it.add(side, MIN['bone'].get(grade(b), 0), 'bone', luck=False, des=True, hidden=True)

    def op_reveal(self, s):
        if getattr(self, 'no_bone', False):
            return
        h = [m for m in self.it.mods if m['hidden']]
        if not h:
            raise Refused('nothing to reveal')
        m = h[0]
        m['hidden'] = False
        fl = MIN['bone'].get(grade(self.p.get('bone', '')), 0)
        cand = [i for i, t in enumerate(self.r['targets']) if t['side'] == m['side'] and i not in self.it.wanted() and self.it.can(t, fl, 'bone')]
        if cand and (self.luck or self.rng.random() < .5):
            m['want'] = cand[0]
            m['group'] = self.r['targets'][cand[0]].get('group')
        elif not self.luck:
            self.check_fail(s)

    def op_fracture_count(self, s):
        n = sum(1 for m in self.it.mods if not m['des'] and not m['frac'])
        if n > 4:
            self.issues.append(('fracture_with_more_than_4', f'{n} modifiers'))
        if n < 4:
            raise Refused(f'fracturing orb needs 4 modifiers, the route brings {n}')

    def op_fracture(self, s):
        self.it.use('fracture', ('Rare',))
        pool = [m for m in self.it.mods if not m['des'] and not m['frac']]
        if len(pool) < 4 or self.it.n('frac'):
            raise Refused('fracturing orb not usable')
        w = [m for m in pool if m['want'] is not None]
        m = self.rng.choice(w) if self.luck and w else self.rng.choice(pool)
        m['frac'] = True
        if m['want'] is None:
            self.check_fail(s)
            raise Stop('wrong line fractured')

    def op_annul_down(self, s):
        """T07 step 1: only the fractured line(s) and one free line stay"""
        while len(self.it.removable()) > 1:
            self.it.use('annul')
            self.protect(self.it.drop(self.it.removable(), 'annul'), s, 'annul')
        if not self.it.n('frac'):
            self.issues.append(('annul_down_without_fracture', self.tid))

    def op_chaos_one(self, s):
        if not [t for i, t in enumerate(self.r['targets']) if i not in self.it.wanted() and t['source'] in ('normal', 'rune_unlocked') and t.get('group') not in {m['group'] for m in self.it.mods if m['group']}
                and (self.it.open(t['side']) or self.it.removable(t['side']))]:
            return                                                   # nothing left for chaos to hit
        for _ in range(8):
            free = self.it.removable()
            if len(free) != 1:
                raise Refused(f'chaos loop with {len(free)} removable lines')
            if free[0]['want'] is not None:
                return
            self.it.use('chaos', ('Rare',))
            self.it.drop(free, 'chaos')
            self.it.add(None, MIN['chaos'].get(grade(self.cur(s)), 0), luck=self.lucky())
        raise Stop('budget')

    def op_repair_plan(self, s):
        pass

    def op_repair(self, s):
        """T08: one junk line on one side; the safest of the three ways that is open"""
        if getattr(self, '_rep', None) == self.k:
            return
        self._rep = self.k
        for _ in range(6):
            miss = [i for i, t in enumerate(self.r['targets']) if i not in self.it.wanted() and t['source'] in ('normal', 'rune_unlocked') and i != self.kept_for_last()]
            sides = [x for x in ('prefix', 'suffix') if any(self.r['targets'][i]['side'] == x for i in miss) and self.junk(x)]
            if not sides:
                return
            side = sides[0]
            other = 'suffix' if side == 'prefix' else 'prefix'
            alone = all(m['want'] is None for m in self.it.removable(side))
            how = (self.r.get('route_steps') or {}).get(str(self.k), {}).get('repair_with', 'chaos') if self.main else 'chaos'
            if how == 'chaos':
                self.it.use('chaos', ('Rare',))
                x = self.it.drop(self.it.removable(side), 'erasure')
                self.protect(x, s, 'erasure')
                m = self.it.add(None, MIN['chaos'].get(grade(self.p['chaos']), 0), luck=self.lucky())
            else:
                self.it.use('annul')
                x = self.it.drop(self.it.removable(side), 'annul')
                self.protect(x, s, 'annul')
                self.it.use('exalt', ('Rare',))
                m = self.it.add(side, MIN['exalt'].get(grade(self.p['exalt']), 0), luck=self.lucky())
            if m['side'] == other and other == self.reserve and not self.it.open(other):
                self.issues.append(('repair_filled_the_reserved_slot', 'chaos may add on the other side'))
            if x['want'] is not None and alone:
                self.issues.append(('lost_a_wanted_line', 'repair'))

    def kept_for_last(self):
        k = self.r['affix_plan'].get('reserve_fills')
        return next((i for i, t in enumerate(self.r['targets']) if t['key'] == k), None)

    def op_mark_plan(self, s):
        pass

    def op_mark(self, s):
        c = self.cur(s)
        todo = [m for m in self.it.mods if m['want'] is None and not m['frac'] and not m['filler']]
        if self.tid.startswith(('T26', 'T38')):
            todo = self.it.removable()[:2] if self.tid.startswith('T38') else self.pick_two()
            if len(todo) < 2:
                raise Refused('two lines to mark are needed')
        if not todo:
            return
        self.it.use('mark')
        if self.it.rarity == 'Normal':
            raise Refused('mark on a normal item')
        if self.it.n('frac'):
            raise Refused('mark on an item with a fractured modifier')
        if self.it.reforged:
            raise Refused('item was already reforged')
        g, kind = MARK_GRADE.get(c), MARK_SLOT.get(c.split(' ')[-1])
        if not g or not (kind == self.it.cat or (kind == 'armour' and self.it.cat == 'belt')):          # game text: Hide = armour or belt
            raise Refused(f'{c} does not fit {self.r["slot"]}')
        if g == 'Basic' and self.it.ilvl > 64:
            raise Refused('basic mark above item level 64')
        for m in todo:
            if m['hidden']:
                raise Refused('an unrevealed desecration should be revealed before marking')
            m.update(want=None, group=None, mark='forge', craft=False, des=False)

    def pick_two(self):
        """bulk double fracture: one line per wanted side"""
        order = [t['side'] for t in self.r['targets'] if t['source'] in ('normal', 'rune_unlocked')][:2]
        out = []
        for x in order:
            c = [m for m in self.it.removable(x) if not any(m is o for o in out)]
            if c:
                out.append(c[0])
        return out

    def op_bloodmark(self, s):
        if not any(a['route'][0].startswith('T11') for a in self.r.get('alternative_routes', [])):
            raise Refused('no bloodmark pool for this slot')
        self.it.use('mark')
        if self.it.n('frac'):
            raise Refused('bloodmark on an item with a fractured modifier')
        if self.it.ilvl < 65:
            raise Refused(f'bloodmark modifiers need item level 65, plan allows {self.it.ilvl}')
        c = [m for m in self.junk('suffix')]
        if not c:
            raise Refused('no suffix to spare for the bloodmark')
        c[0].update(mark='blood', want=None)

    def op_reforge(self, s):
        ms = [m for m in self.it.mods if m['mark']]
        if not ms:
            if self.tid.startswith('T10'):
                return                                               # nothing was bad: the step is skipped
            raise Refused('reforge without a mark')
        self.it.use('reforge')
        if self.it.reforged:
            raise Refused('second reforge')
        self.it.reforged = True
        fl = MIN['mark'].get(MARK_GRADE.get(self.p.get('mark'), ''), 0)
        hit = 0
        for m in ms:
            self.it.mods.remove(m)
        for m in ms:
            x = self.it.add(m['side'], fl, luck=self.lucky() if m['mark'] == 'forge' else False, frac=True)
            hit += x['want'] is not None
            if m['mark'] == 'blood':
                x['filler'] = True
        if not hit and self.tid.startswith(('T26', 'T38')):
            self.check_fail(s)
            raise Stop('no wanted line, next base')
        if self.tid.startswith(('T26', 'T38')):
            for x in ('prefix', 'suffix'):                           # one hit, one miss: count again whether the wanted lines still fit
                if sum(m['frac'] and m['want'] is None for m in self.it.on(x)) + sum(t['side'] == x and t['required'] for t in self.r['targets']) + any(
                        t['side'] == x and t['source'] == 'desecrated' and not t['required'] for t in self.r['targets']) > 3:
                    raise Stop('the missed line takes a slot the plan needs')

    def op_crafted_check(self, s):
        if self.it.n('craft') >= self.it.crafted_limit:
            raise Refused('second crafted modifier')

    def op_crafted(self, s):
        i = next((i for i, t in enumerate(self.r['targets']) if t['source'] == 'crafted'), None)
        side = self.r['targets'][i]['side'] if i is not None else self.alt_side()
        self.it.use('essence', ('Rare',))
        if self.it.n('craft') >= self.it.crafted_limit:
            raise Refused('second crafted modifier')
        other = 'suffix' if side == 'prefix' else 'prefix'
        pick = [x for x in ((side,) if not self.it.open(side) else (other, side)) if self.junk(x)]
        if not pick:
            free = [x for x in self.it.open() if len(self.it.open()) == 1 or not (x == self.reserve and self.reserve_open() and x != side and len(self.it.on(x)) == self.it.lim() - 1)]
            if not free:
                raise Refused('no line to give up for the crafted modifier')
            self.it.use('exalt', ('Rare',))
            self.it.add(free[0], 0, luck=False)                       # the filler named in on_fail
            self.used_filler = True
            pick = [free[0]] if free[0] == side or self.it.open(side) else [side]
        x = self.it.drop(self.it.removable(pick[0]), 'crafted modifier')
        self.protect(x, s, 'crafted modifier')
        if x['want'] is not None:
            self.risks.append(('crafted modifier removes a random line of that side', self.tid))
        self.it.add(side, 0, want=i, luck=False, craft=True, filler=i is None)

    def alt_side(self):
        o = self.r.get('crafted_options') or []
        return (o[0].get('side') if o else None) or 'suffix'

    def op_breach(self, s):
        if self.it.cat != 'jewellery':
            raise Refused('Essence of the Breach: rings and amulets only')
        self.it.use('essence', ('Rare',))
        if self.it.n('craft') >= self.it.crafted_limit:
            raise Refused('second crafted modifier')
        if not self.it.removable('prefix'):
            if not self.it.open('prefix'):
                raise Refused('no prefix can be removed')
            self.it.use('exalt', ('Rare',))
            self.it.add('prefix', 0, luck=False)
        j = self.it.removable('prefix')
        x = self.it.drop(j, 'breach')
        self.protect(x, s, 'breach')
        if x['want'] is not None and not any(y.startswith('T07') for y in self.route[self.k + 1:self.k + 2]):     # T07 empties the item anyway
            self.risks.append(('Essence of the Breach takes a random prefix', self.tid))
        self.it.add('prefix', 0, luck=False, craft=True, frac=True, filler=True)
        self.quality_cap = 40

    def op_catalyst_exalt(self, s):
        """one exalt with quality; fills like T04"""
        self.it.quality = 20
        if len(self.it.mods) < 5:
            self.op_exalt_fill({**s, 'uses': ['{exalt}']})
            self.it.quality = 0

    def op_catalyst(self, s):
        self.it.use('quality')
        self.it.quality = 20

    def op_astrid(self, s):
        self.it.use('socket')
        if self.it.cat not in ('weapon', 'armour'):
            raise Refused('no augment socket on this slot')
        self.it.crafted_limit = 2

    def op_rune(self, s):
        self.it.use('socket')
        if self.it.cat not in ('weapon', 'armour'):
            raise Refused('no augment socket on this slot')
        self.it.runes.add(self.p['rune'])

    def op_abyss(self, s):
        self.op_crafted_check(s)
        self.it.use('essence', ('Rare',))
        side = self.reserve or 'prefix'
        x = (self.junk(side) or self.junk() or self.it.removable(side))
        x = self.it.drop(x, 'abyss')
        self.protect(x, s, 'abyss')
        self.bone_side = x['side']
        self.it.add(x['side'], 0, luck=False, craft=True, filler=True)

    def op_abyss_bone(self, s):
        m = next(m for m in self.it.mods if m['filler'] and m['craft'])
        self.it.mods.remove(m)
        self.op_desecrate(s)
        self.op_reveal(s)

    def op_lock(self, s):
        self.it.use('lock_item')
        self.it.lock = 'set'

    def op_quality(self, s):
        self.it.use('quality')
        if self.it.cat in ('jewellery', 'belt') or self.r['slot'] == 'quiver':
            raise Refused('no whetstone/scrap quality on this slot')
        self.it.quality = 20

    def op_socket(self, s):
        self.it.use('socket')
        if self.it.cat not in ('weapon', 'armour') or self.r['slot'] == 'quiver':
            raise Refused('no augment socket on this slot')
        self.it.sockets = 1

    def op_socket_rune(self, s):
        self.it.use('socket')

    def op_optional(self, s):
        pass

    def op_divine(self, s):
        self.it.use('divine')

    def op_sanctify(self, s):
        if any(m['hidden'] for m in self.it.mods):
            self.issues.append(('sanctify_before_reveal', self.tid))
        self.it.use('sanctify', ('Rare',))
        self.it.sanctified = True

    def op_flux(self, s):
        self.it.use('flux', ('Magic', 'Rare'))
        if not any(t.get('group') in ('FireResistance', 'ColdResistance', 'LightningResistance', 'ChaosResistance') for t in self.r['targets']):
            raise Refused('no resistance to change')

    def op_vaal(self, s):
        self.it.use('vaal')
        self.it.corrupted = True

    def op_putrefy(self, s):
        self.it.use('bone', ('Rare',))
        self.it.mods, self.it.corrupted = [], True

    def op_anoint(self, s):
        self.it.use('anoint')
        if self.r['slot'] != 'amulet':
            raise Refused('anoint: amulets only')

    def op_runeforge(self, s):
        self.it.use('runeforge')
        if self.it.cat != 'armour':
            raise Refused('runeforging: armour, shields and foci only')

    def op_junk_bone(self, s):
        """T28: desecrate first and keep a junk line as a blocker, on the side that is not reserved"""
        self.bone_side = self.it.open()[0] if self.it.open() else 'prefix'
        self.op_desecrate({**s, 'uses': ['{bone}']})
        for m in self.it.mods:
            if m['hidden']:
                m.update(hidden=False, filler=True)

    def op_exalt_two(self, s):
        for _ in range(2):
            if not self.it.open():
                raise Refused('two open affixes are needed')
            self.it.use('exalt', ('Rare',))
            self.it.add(None, MIN['exalt'].get(grade(self.p['exalt']), 0), luck=self.lucky())

    def op_light(self, s):
        self.it.use('annul')
        d = self.it.removable(only=lambda m: m['des'])
        if not d:
            raise Refused('Omen of Light: no desecrated modifier')
        self.reserve = self.bone_side = d[0]['side']
        self.it.mods.remove(d[0])

    def op_fill_junk(self, s):
        """T26: make the cheap bases rare and full enough to mark"""
        if self.it.rarity != 'Rare':
            self.it.use('alchemy', ('Normal', 'Magic'))
            self.it.rarity = 'Rare'
            self.it.mods = []
            for _ in range(4):
                self.it.add(luck=False)

    def op_block(self, s):
        while len(self.pick_two()) < 2:
            self.it.use('exalt', ('Rare',))
            need = [t['side'] for t in self.r['targets'] if t['source'] in ('normal', 'rune_unlocked')][:2]
            have = [m['side'] for m in self.pick_two()]
            side = next(x for x in need if have.count(x) < need.count(x))
            self.it.add(side, 0, luck=False)

    def op_annul_chaos(self, s):
        self.op_annul_down(s)
        if self.it.open() and not self.it.removable():
            self.it.use('exalt', ('Rare',))
            self.it.add(luck=self.lucky())
        self.op_chaos_one({**s, 'uses': ['{chaos}']})

    def op_finish(self, s):
        self.route = [*self.route[:self.k + 1], 'T05_desecrate_finish']
        self.op_exalt_fill({**s, 'uses': ['{exalt}']})

    def op_magic_pair(self, s):
        """transmute + augment in one step; both are needed for a flask or jewel"""
        if self.merged and self.it.rarity != 'Normal':
            return                                                   # T30 step 3: start where the rarity allows
        self.it.use('transmute', ('Normal',))
        self.it.rarity = 'Magic'
        for k in ('transmute', 'augment'):
            self.it.add(None, MIN[k].get(grade(self.p[k]) if '{' + k + '}' in s['uses'] else '', 0), luck=self.lucky())

    def op_jewel_last(self, s):
        """one line from an emotion (crafted) or a bone, whichever fits the last target"""
        if not self.it.open():
            j = self.junk()
            if not j:
                return
            self.it.use('annul')
            self.it.drop(j, 'annul')
        self.it.use('essence', ('Rare',))
        side = self.it.open()[0]
        miss = [i for i, t in enumerate(self.r['targets']) if i not in self.it.wanted() and t['side'] == side]
        self.it.add(side, 0, want=miss[0] if miss else None, luck=False, craft=True)

    def op_flask_quality(self, s):
        self.it.use('quality')

    def op_mark_reforge(self, s):
        """T38: both lines of a magic item, one reforge"""
        self.op_mark(s)
        self.op_reforge(s)

    def op_three_to_one(self, s):
        """three of the same rarity give one new item of that rarity, unidentified"""
        self.it.mods, self.it.rarity, self.merged = [], self.rng.choice(['Normal', 'Magic', 'Rare']), True
        for _ in range({'Normal': 0, 'Magic': 2, 'Rare': 3}[self.it.rarity]):
            self.it.add(luck=False)

    def op_light_then_bone(self, s):
        self.op_light(s)

    # ---- templates that no recipe lists as a route: walked on their own (see SOLO)
    def op_retry_crafted(self, s):
        d = [m for m in self.it.mods if m['des']]
        side = d[0]['side'] if d else None
        if not d or [m for m in self.it.removable(side) if not m['des']]:
            raise Refused('T05R B needs the desecrated line to be the only removable one on its side')
        self.op_alloy_over_desecrated(s)

    def op_alloy_over_desecrated(self, s):
        self.it.use('essence', ('Rare',))
        if self.it.n('craft') >= self.it.crafted_limit:
            raise Refused('second crafted modifier')
        d = next(m for m in self.it.mods if m['des'])
        self.protect(self.it.drop(self.it.removable(d['side']), 'alloy'), s, 'alloy')
        self.it.add(d['side'], 0, luck=False, craft=True)
        self.bone_side, self.no_bone = d['side'], False

    def op_retry_mark(self, s):
        d = next(m for m in self.it.mods if m['des'])
        self.it.use('mark')
        if self.it.n('frac') or self.it.reforged:
            raise Refused('mark on an item with a fractured modifier')
        d.update(des=False, want=None, group=None, mark='forge')

    def op_retry_annul(self, s):
        d = next(m for m in self.it.mods if m['des'])
        self.it.use('annul')
        if self.it.drop(self.it.removable(d['side']), 'annul')['want'] is not None:
            self.risks.append(('annul on one side may take a wanted line', self.tid))
        if self.it.n('des'):
            raise Stop('the desecrated line is still there: T05R A or stop')

    def op_upgrade_mark(self, s):
        self.it.use('mark')
        if self.it.ilvl > 35 or self.it.n('frac') or self.it.rarity == 'Normal':
            raise Refused('upgrade mark: item level 35 or lower, magic or rare, nothing fractured')
        self.it.mods[0]['mark'] = 'up'
        self.it.reforged = True

    def op_finish_quality(self, s):
        self.op_quality(s)
        self.op_socket(s)

    def op_flux_skill(self, s):
        self.it.use('flux', ('Magic', 'Rare'))

    def op_bloodmark_first(self, s):
        self.it.use('divine')
        self.it.use('mark')
        if self.it.n('frac') or self.it.ilvl < 65:
            raise Refused('bloodmark: nothing fractured, item level 65')
        self.it.drop(self.it.removable('suffix'), 'bloodmark')
        self.it.add('suffix', 0, luck=False, mark='blood')

    def op_fracture_marked(self, s):
        self.op_fracture(s)
        if any(m['mark'] and m['frac'] for m in self.it.mods):
            raise Stop('the marked line was fractured')

    # ---- failures: what the text sends the player to must be possible right now
    def check_fail(self, s):
        for f in s['on_fail']:
            if '안 찍힘' in f['if']:                                 # another kind of failure than the one that just happened
                continue
            for t in re.findall(r'T\d\d', f['then']):
                self.fail_refs.append((self.tid, s['n'], t, self.usable(t, f)))

    def usable(self, t, f):
        it = self.it
        if it.corrupted or it.sanctified:
            return 'item finished'
        if t in ('T10', 'T11', 'T26', 'T38') and (it.n('frac') or it.reforged) and '분열' not in f['if'] + f['then']:
            return 'marks are impossible, the item has a fractured modifier'
        if t == 'T09' and it.n('frac'):
            return 'already fractured'
        if t in ('T02', 'T03', 'T01') and it.rarity == 'Rare':
            return 'item is already rare'
        if t in ('T06', 'T13', 'T14') and it.n('craft') >= it.crafted_limit:
            return 'crafted slot is taken'
        return 'ok'


def load(n):
    return json.loads((D / n).read_text(encoding='utf-8'))


def prepare(R, G):
    """levels of the accepted tiers, from the pool tables that pob_check.py compares with PoB2"""
    for r in R:
        for t in r.get('targets', []):
            if t['source'] not in ('normal', 'rune_unlocked'):
                t['_levels'] = {'all': [], 'accept': []}
                continue
            c = r['classes'][0]
            if t.get('group_by_class') and c not in t['group_by_class']:
                c = next(iter(t['group_by_class']))
            g = (t.get('group_by_class') or {}).get(c) or t['group']
            pool = G['classes'][c]['pool'] if t['source'] == 'normal' else G['classes'][c]['rune_unlocked'][t['rune']]
            lv = [G['mods'][i]['level'] for i in pool[f'{g}|{t["side"]}']]
            n = int(re.search(r'(\d+)등급$', t['accept_tiers'])[1])
            t['_levels'] = {'all': lv, 'accept': lv[:n]}
        if r.get('params', {}).get('essence'):
            c = r['classes'][0]
            e = next((x for x in G['classes'][c]['crafted'] if x['name'] == r['params']['essence']), None)
            r['params']['_essence_group'] = e and e['group']


# state in which each alternative route is meant to start
def after(*route):
    def f(run):
        run.it = Item(run.r, run.rng)
        run.run(route)
    return f


ALT = {'T10_forgemark_repair': ('junk', 2), 'T06_crafted_finish': ('junk', 1), 'T23_astrid_double_crafted': ('essence', 1), 'T11_bloodmark_finish': ('junk_suffix', 1), 'T13_abyssal_mark': ('junk', 1),
       'T26_bulk_double_fracture': ('normal', 0), 'T38_magic_double_fracture': ('normal', 0), 'T28_junk_blocker': ('open', 3), 'T27_flux_resistance': ('done', 0), 'T29_genesis_start': ('done', 0),
       'T30_three_to_one': ('normal', 0), 'T31_anoint': ('done', 0), 'T32_runeforge_ward': ('done', 0)}


def alt_start(kind, n):
    def f(run):
        it, r = run.it, run.r
        if kind == 'normal':
            return
        it.rarity = 'Rare'
        last = run.kept_for_last()
        order = [i for i, t in enumerate(r['targets']) if t['source'] in ('normal', 'rune_unlocked') and i != last]
        it.runes |= {t['rune'] for t in r['targets'] if t.get('rune')}
        if kind == 'essence':
            it.add(want=order.pop(0), craft=True)
        for i in order[:2 if kind == 'open' else len(order) if kind == 'done' else max(1, len(order) - n)]:
            if it.open(r['targets'][i]['side']):
                it.add(want=i)
        for _ in range(0 if kind in ('open', 'done') else n):
            side = 'suffix' if kind == 'junk_suffix' else None
            free = [s for s in it.open(side) if s != run.reserve or len(it.on(s)) < it.lim() - 1] or it.open(side)
            if free:
                it.add(free[0], luck=False)
    return f


def check(r, T, runs, rng, risks=None):
    out = []
    head = lambda a: next(x for x in a['route'] if not x.startswith('T25'))                       # noqa: E731
    routes = [('main', r['route'], None)] + [(f'alt:{head(a)}', a['route'], alt_start(*ALT[head(a)])) for a in r.get('alternative_routes', [])]
    ilv = {f'alt:{head(a)}': a.get('item_level_min', 0) for a in r.get('alternative_routes', [])}
    for name, route, start in routes:
        seen = set()

        def note(kind, detail, seen=seen, name=name):
            if (kind, detail) not in seen:
                seen.add((kind, detail))
                out.append((r['id'], name, kind, detail))
        best = None
        for _ in range(12):                                     # the good path: every wanted outcome that exists
            run = Runner(r, T, rng, luck=True)
            run.it.ilvl = max(run.it.ilvl, ilv.get(name, 0))
            try:
                it = run.run(route, start)
                miss = [t['key'] for i, t in enumerate(r['targets']) if t['required'] and i not in it.wanted()]
                best = miss if best is None or len(miss) < len(best) else best
                for x in run.issues:
                    note(*x)
            except Refused as e:
                note('refused', f'{getattr(run, "tid", "start")} step {getattr(run, "step", {"n": 0})["n"]}: {e}')
            except Stop as e:
                note('stops_on_the_good_path', str(e))
            if best == [] and name == 'main':
                break
        if name == 'main' and best:
            note('good_path_misses_a_required_target', ', '.join(best))
        for _ in range(runs):                                   # any outcome
            run = Runner(r, T, rng)
            run.it.ilvl = max(run.it.ilvl, ilv.get(name, 0))
            try:
                run.run(route, start)
            except Refused as e:
                note('refused_after_bad_luck', f'{getattr(run, "tid", "start")} step {getattr(run, "step", {"n": 0})["n"]}: {e}')
            except Stop:
                pass
            if risks is not None:
                risks.update((r['id'], name, d, t) for d, t in run.risks)
            for x in run.issues:
                note(*x)
            for tid, n, t, ok in run.fail_refs:
                if ok != 'ok':
                    note('failure_advice_impossible', f'{tid} step {n} -> {t}: {ok}')
    return out


def solo(R, T, rng, runs):
    """templates outside the recipe routes; the item they need is built by hand"""
    r = next(x for x in R if x['id'] == 'ring.life_res.high')
    w = next(x for x in R if x['id'] == 'bow.physical_attack.high')
    low = {**r, 'start': {**r['start'], 'item_level_min': 35}}

    def item(run, frac=(), des=None, lines=((0, None), (1, None), (None, 'suffix'))):
        run.it.rarity = 'Rare'
        for i, side in lines:
            run.it.add(side, want=i, luck=False, frac=i in frac)
        if des:
            run.it.add(des, luck=False, des=True)

    def only(tid, n):
        return {**T, tid: {**T[tid], 'steps': [s for s in T[tid]['steps'] if s['n'] in n]}}
    again = ['T05R_abyss_retry', 'T05_desecrate_finish']
    p, x = 'prefix', 'suffix'
    S = [('T05R A (light)', r, only('T05R_abyss_retry', [1]), again, lambda q: item(q, des=p)),
         ('T05R B (alloy over it)', r, only('T05R_abyss_retry', [2]), again, lambda q: item(q, frac=(0,), des=p)),
         ('T05R C (mark it)', r, only('T05R_abyss_retry', [3]), [*again, 'T10_forgemark_repair'], lambda q: item(q, des=p)),
         ('T05R D (annul the side)', r, only('T05R_abyss_retry', [4]), again, lambda q: item(q, des=p)),
         ('T12', low, T, ['T12_upgrade_mark_campaign'], item), ('T15', r, T, ['T15_alloy_desecrate_loop', 'T05R_abyss_retry'], None),
         ('T16', w, T, ['T16_putrefaction'], item), ('T20', r, T, ['T20_vaal'], item), ('T34', w, T, ['T34_perfect_flux_skill'], item),
         ('T36', r, T, ['T36_bloodmark_then_fracture', 'T07_chaos_loop'], lambda q: item(q, lines=((0, None), (1, None), (None, x), (None, p))))]
    out = []
    for name, rec, TT, route, make in S:
        if name == 'T15':
            route, make = route[:1], lambda q: item(q, frac=(0,), des=p, lines=((0, None), (1, None)))
        for _ in range(runs):
            run = Runner(rec, TT, rng)
            try:
                run.run(route, make)
            except Refused as e:
                out.append((name, str(e)))
            except Stop:
                pass
            out += [(name, str(i)) for i in run.issues]
    return [s[0] for s in S], sorted(set(out))


def structure(T, rec):
    """every step has an op; every random step says what to do when it fails; every T.. named exists"""
    bad = []
    ids = {t[:3] for t in T} | {'T05R'[:4]}
    RANDOM = {'transmute', 'augment', 'magic_loop', 'regal', 'exalt_fill', 'reveal', 'fracture', 'chaos_one', 'annul_chaos', 'repair', 'reforge', 'crafted', 'breach', 'catalyst_exalt', 'exalt_two', 'vaal',
              'putrefy', 'divine', 'sanctify', 'abyss_bone'}
    for t in T.values():
        for s in t['steps']:
            if not s.get('op'):
                bad.append((t['id'], s['n'], 'no op'))
            if s.get('op') in RANDOM and not s['on_fail']:
                bad.append((t['id'], s['n'], f'random step ({s["op"]}) without a next action on failure'))
            for f in s['on_fail']:
                if not f['then'].strip():
                    bad.append((t['id'], s['n'], 'empty next action'))
                bad += [(t['id'], s['n'], f'unknown template {x}') for x in re.findall(r'T\d\d', f['then'] + s['do']) if x not in ids]
    bad += [('recovery_table', 0, f'unknown template {x}') for r in rec for x in re.findall(r'T\d\d', r['next']) if x not in ids]
    return bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', type=int, default=40)
    ap.add_argument('--out')
    ap.add_argument('--only')
    a = ap.parse_args()
    tj = load('templates.json')
    T = {t['id']: t for t in tj['templates']}
    R = load('recipes.json')['recipes']
    prepare(R, load('mod_groups.json'))
    rng = random.Random(1)
    st = structure(T, tj['recovery_table'])
    names, sb = solo(R, T, rng, 60)
    print('templates walked on their own:', len(names), 'problems', sb)
    st += [('solo', 0, f'{n}: {d}') for n, d in sb]
    risks = set()
    rows = [x for r in R if r['applicable'] and (not a.only or a.only in r['id']) for x in check(r, T, a.runs, rng, risks)]
    nroute = sum(1 + len(r.get('alternative_routes', [])) for r in R if r['applicable'])
    print('templates', len(T), 'structure problems', len(st))
    for x in st:
        print('  ', x)
    print('recipes', sum(r['applicable'] for r in R), 'routes', nroute, 'runs', nroute * (a.runs + 12), '| recipes with a finding', len({x[0] for x in rows}), 'on the main route', len({x[0] for x in rows if x[1] == 'main'}))
    c = Counter((x[1], x[2], x[3]) for x in rows)
    for (n, k, d), v in c.most_common(60):
        print(f'  {v:4} {n:32} {k}: {d}  e.g. {next(x[0] for x in rows if x[1:] == (n, k, d))}')
    rk = Counter((n.split(':')[0], t, d) for _i, n, d, t in risks)
    print('losses the step warns about (not errors), number of routes:')
    for (n, t, d), v in rk.most_common():
        print(f'  {v:4} {n:5} {t}: {d}')
    if a.out:
        Path(a.out).write_text(json.dumps({'recipes': sum(r['applicable'] for r in R), 'routes': nroute, 'structure': st, 'declared_risks': [dict(route=n, template=t, what=d, routes=v) for (n, t, d), v in rk.most_common()], 'findings': [dict(route=n, kind=k, detail=d, recipes=v) for (n, k, d), v in c.most_common()]},
                                          ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    sys.exit(bool(rows or st))
