"""빌드 설계: check a build against a farming target (T15 etc.) and a button budget, and price its gear.

Button budget (the player's rule): normal monsters die to ONE skill (button 1 only), rares within 2 skills
(buttons 1-2), bosses within a 4-skill rotation (buttons 1-4). The coach turns that into kill-time checks:
  normal : hits to kill with button 1 alone            <= normal_hits   (default 1)
  rare   : seconds to kill with buttons 1-2            <= rare_seconds  (default 3)
  boss   : seconds to kill with buttons 1-4            <= boss_seconds  (default 30)
DPS / hit come from PoB2 (one calculation per button set). Monster life = PoB2's monster life table at the
area level x rarity multiplier x (1 + waystone "more life"). Multipliers that are not verified stay empty and
the check says so instead of guessing.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import datastore

# PoB2 v0.26.0 src/Data/Misc.lua data.monsterLifeTable (index = monster level 1..100)
LIFE_TABLE = (15, 20, 24, 28, 33, 38, 45, 50, 58, 67, 78, 89, 103, 118, 134, 158, 178, 200, 224, 249, 276, 305, 335,
              366, 400, 434, 472, 510, 551, 593, 637, 683, 731, 790, 853, 921, 995, 1074, 1160, 1253, 1353, 1462,
              1578, 1705, 1841, 1967, 2101, 2244, 2395, 2556, 2726, 2909, 3102, 3307, 3525, 3756, 4002, 4264, 4540,
              4834, 5147, 5478, 5829, 6203, 6555, 7079, 7646, 8257, 8918, 11148, 11984, 12882, 13849, 14887,
              18609, 20005, 21505, 23118, 24852, 31065, 31997, 32956, 33945, 34963, 36012, 37093, 38206, 39352,
              40532, 41748, 43001, 44291, 45619, 46988, 48398, 49850, 51345, 52885, 54472, 56106)

# Waystone tier -> area level (endgame research: T1-5 = 65-69, T6-10 = 70-74, so Tn = 64 + n)
def area_level(tier: int) -> int:
    return 64 + int(tier)


def monster_life(level: int) -> int:
    level = max(1, min(len(LIFE_TABLE), int(level)))
    return LIFE_TABLE[level - 1]


@dataclass
class Rules:
    tier: int = 15
    budget_div: float = 10.0
    normal_hits: float = 1.0
    rare_seconds: float = 3.0
    boss_seconds: float = 30.0
    magic_mult: float | None = None       # x normal life; None = not verified
    rare_mult: float | None = None
    boss_mult: float | None = None
    more_life_pct: float = 0.0            # waystone "monsters have X% more life" (player enters what they roll)
    source: str = ''                       # where the multipliers came from
    estimated: tuple = ()                  # multiplier keys that are assumptions, not game data (e.g. boss_mult)

    def life(self, kind):
        base = monster_life(area_level(self.tier)) * (1 + self.more_life_pct / 100.0)
        mult = {'normal': 1.0, 'magic': self.magic_mult, 'rare': self.rare_mult, 'boss': self.boss_mult}[kind]
        return None if mult is None else base * mult


def load_rules() -> Rules:
    """Defaults from data/monster_model.json if research filled them in (still marked with their source)."""
    r = Rules()
    try:
        d = datastore.load('monster_model.json')
    except (OSError, ValueError):
        return r
    for k in ('magic_mult', 'rare_mult', 'boss_mult'):
        v = (d.get(k) or {}).get('value') if isinstance(d.get(k), dict) else d.get(k)
        if isinstance(v, (int, float)):
            setattr(r, k, float(v))
            if isinstance(d.get(k), dict) and d[k].get('status') != 'confirmed':
                r.estimated += (k,)
    r.source = d.get('source', '')
    return r


@dataclass
class Check:
    kind: str                  # 'normal' / 'rare' / 'boss'
    label: str
    buttons: int
    ok: bool | None            # None = can't tell (multiplier or DPS unknown)
    value: str
    need: str
    note: str = ''
    assumed: bool = False      # verdict rests on an estimated multiplier: shown as '가정상', never a plain pass


# A tougher-boss scenario, not a measured T15 value: Gressor-Kul (poe2db Augury) 475,238 HP at area level 65
# = 475,238 / 6,555 / 29 ~ 2.5x the plain unique multiplier.
BOSS_HARD_SCENARIO = 2.5


def checks(rules: Rules, stats_by_buttons: dict, errors=None) -> list:
    """stats_by_buttons = {1: stats, 2: stats, 4: stats} from PoB2. A missing button set is never replaced by
    another one (a 4-button DPS must not pass a 2-button line): that line is withheld with the reason."""
    errors = errors or {}
    out = []
    s1 = stats_by_buttons.get(1) or {}
    life = rules.life('normal')
    hit = s1.get('AverageHit')
    if hit:
        hits = life / float(hit)
        out.append(Check('normal', '일반 몬스터 (1버튼)', 1, hits <= rules.normal_hits + 1e-9,
                         f'한 방 {float(hit):,.0f} · {hits:.1f}방에 죽음', f'{rules.normal_hits:g}방 이하 (생명력 {life:,.0f})'))
    else:
        why = f'1버튼 계산 실패: {errors[1]}' if 1 in errors else '계산 엔진 미연결이거나 주 스킬이 없어요'
        out.append(Check('normal', '일반 몬스터 (1버튼)', 1, None, 'PoB2 한 방 피해 없음',
                         f'생명력 {life:,.0f}', why))
    for kind, label, n, limit in (('rare', '정예 (최대 2버튼)', 2, rules.rare_seconds),
                                  ('boss', '보스 (최대 4버튼)', 4, rules.boss_seconds)):
        st = stats_by_buttons.get(n) or {}
        if n in errors or (stats_by_buttons and n not in stats_by_buttons):
            out.append(Check(kind, label, n, None, f'{n}버튼 계산 실패', f'{limit:g}초 이내',
                             f'보류: {errors.get(n, "결과 없음")} (다른 버튼 수 결과로 대신 판정하지 않아요)'))
            continue
        life = rules.life(kind)
        dps = st.get('CombinedDPS') or st.get('TotalDPS')
        if life is None:
            out.append(Check(kind, label, n, None, f'DPS {float(dps):,.0f}' if dps else 'DPS 없음',
                             f'{limit:g}초 이내', f'{"정예" if kind == "rare" else "보스"} 생명력 배수 미확인: 판정 보류 '
                             f'(필요 DPS = 생명력 ÷ {limit:g}초)'))
            continue
        if not dps:
            out.append(Check(kind, label, n, None, 'DPS 없음', f'{limit:g}초 이내 (생명력 {life:,.0f})',
                             '계산 엔진 미연결'))
            continue
        sec = life / float(dps)
        assumed = f'{kind}_mult' in rules.estimated
        note = ''
        if assumed and kind == 'boss':
            hard = sec * BOSS_HARD_SCENARIO
            note = (f'보스 미검증: 일반 고유 몬스터 ×{rules.boss_mult:g} 가정이에요. 단단한 보스(예: Gressor-Kul, '
                    f'약 ×{BOSS_HARD_SCENARIO:g})면 {hard:.1f}초. 무적·이동 시간은 빠져 있어요.')
        elif assumed:
            note = '배수가 추정값이라 가정상 판정이에요.'
        out.append(Check(kind, label, n, sec <= limit, f'DPS {float(dps):,.0f} · {sec:.1f}초',
                         f'{limit:g}초 이내 (생명력 {life:,.0f}, 필요 DPS {life / limit:,.0f})', note, assumed))
    return out


# ------------------------------------------------------------------ which skill groups are buttons

ALWAYS_ON = re.compile(r'herald|aura|grace|determination|discipline|purity|clarity|vitality|haste|precision|'
                       r'wind dancer|combat frenzy|berserk|archmage|attrition|ghost dance|charge infusion|'
                       r'cast on|trinity|mana remnants|iron reflexes|elemental conflux|'
                       r'blood magic|life remnants|scavenged plating|shield wall|lingering illusion|mirage deadeye',
                       re.I)
# Weapon-granted default attacks: never a planned button (the player can still turn one on)
DEFAULT_ATTACK = re.compile(r'^(bow shot|crossbow shot|default attack|melee strike|spear stab|quarterstaff strike)$', re.I)


def default_buttons(summary):
    """[(group index, title, 'always' / 'button' / 'off', order)] - the main group is button 1; buff-like groups
    are 'always' (no press); everything else enabled is a later button in socket order. Player can change it."""
    out, order = [], 2
    for g in summary.groups:
        names = ' '.join(x.name for x in g.gems if not x.support)
        if not g.enabled or not any(not x.support for x in g.gems):
            out.append((g.index, g.title, 'off', 0))
        elif g.index == summary.main_group:
            out.append((g.index, g.title, 'button', 1))
        elif DEFAULT_ATTACK.match(names.strip()):
            out.append((g.index, g.title, 'off', 0))
        elif ALWAYS_ON.search(names):
            out.append((g.index, g.title, 'always', 0))
        else:
            out.append((g.index, g.title, 'button', order))
            order += 1
    return out


def groups_for(plan, n):
    """Enabled socket groups when the player uses buttons 1..n (always-on groups are always in)."""
    return [i for i, _t, kind, order in plan if kind == 'always' or (kind == 'button' and 1 <= order <= n)]


# ------------------------------------------------------------------ gear and budget

SLOT_CLASS = {'Bow': 'Bows', 'Crossbow': 'Crossbows', 'Wand': 'Wands', 'Staff': 'Staves',
              'Quarterstaff': 'Quarterstaves', 'Sceptre': 'Sceptres', 'One Hand Mace': 'One Hand Maces',
              'Two Hand Mace': 'Two Hand Maces', 'Spear': 'Spears', 'Flail': 'Flails', 'Dagger': 'Daggers',
              'Body Armour': 'Body Armours', 'Helmet': 'Helmets', 'Gloves': 'Gloves', 'Boots': 'Boots',
              'Shield': 'Shields', 'Buckler': 'Bucklers', 'Focus': 'Foci', 'Amulet': 'Amulets', 'Ring': 'Rings',
              'Belt': 'Belts', 'Quiver': 'Quivers', 'Jewel': 'Jewels', 'Charm': 'Charms'}

RECIPE_SLOT = {'Bows': 'Bow', 'Quivers': 'Quiver', 'Rings': 'Ring', 'Amulets': 'Amulet', 'Belts': 'Belt',
               'Boots': 'Boots', 'Gloves': 'Gloves', 'Helmets': 'Helmet', 'Body Armours': 'Body Armour',
               'Shields': 'Shield', 'Sceptres': 'Sceptre', 'Jewels': 'Jewel', 'Wands': 'Wand/Staff/Focus',
               'Staves': 'Wand/Staff/Focus', 'Foci': 'Wand/Staff/Focus'}


@dataclass
class GearRow:
    slot: str
    name: str
    rarity: str
    item_class: str
    item: object = None
    price_chaos: float | None = None
    price_note: str = ''
    recipes: list = field(default_factory=list)     # [(id, title, est_cost)]


def item_class_for(base_name):
    from .craft import moddb
    b = moddb.base(base_name) if base_name else None
    if b is None:
        return ''
    return SLOT_CLASS.get(b.type, b.type + 's' if b.type else '')


def pob_item(text):
    """PoB item text (no '--------' separators): Rarity line, then name + base (unique/rare) or base."""
    from .items import model
    lines = [x.strip() for x in (text or '').splitlines() if x.strip()]
    rarity, rest = '', lines
    if lines and lines[0].lower().startswith('rarity:'):
        rarity, rest = lines[0].split(':', 1)[1].strip().title(), lines[1:]
    name = base = ''
    if rarity in ('Unique', 'Rare') and len(rest) >= 2:
        name, base = rest[0], rest[1]
    elif rest:
        base = rest[0]
    return model.Item(raw=text, rarity=rarity, name=name, base=base)


def gear_rows(summary) -> list:
    rows = []
    for slot, eq in (summary.items or {}).items():
        it = pob_item(eq.text)
        cls = item_class_for(it.base)
        it.item_class = cls
        rows.append(GearRow(slot, it.name or it.base or slot, it.rarity, cls, it, recipes=recipes_for(cls)))
    return rows


def recipes_for(item_class):
    want = RECIPE_SLOT.get(item_class)
    if not want:
        return []
    try:
        rec = datastore.load('recipes.json')
    except (OSError, ValueError):
        return []
    out = []
    for r in rec.get('recipes', []):
        if r.get('slot') == want:
            tiers = r.get('tiers') or []
            cost = ' / '.join(f'{t.get("tier")}: {t.get("est_cost")}' for t in tiers if t.get('est_cost'))
            out.append((r.get('id'), r.get('archetype') or r.get('id'), cost))
    return out


def price_rows(rows, league, ninja=None):
    """Uniques get a poe.ninja price; rares are 'trade site' (no public price). ninja(league, item) -> dict."""
    from .market import prices
    ninja = ninja or prices.unique_price
    for r in rows:
        if r.rarity == 'Unique':
            try:
                p = ninja(league, r.item)
                r.price_chaos = float(p.get('value')) if p.get('value') is not None else None
                r.price_note = f'poe.ninja · 매물 {p.get("listings") or "?"}개'
            except Exception as exc:
                r.price_note = f'공개 시세 없음 ({str(exc)[:40]})'
        elif r.rarity in ('Rare', 'Magic'):
            r.price_note = '희귀: 공개 시세 없음 → 거래소 버튼으로 호가 확인'
        else:
            r.price_note = ''
    return rows


def budget_line(rows, div_chaos, budget_div):
    known = [r.price_chaos for r in rows if r.price_chaos is not None]
    unknown = [r for r in rows if r.price_chaos is None and r.rarity in ('Rare', 'Magic', 'Unique')]
    total = sum(known)
    if not div_chaos:
        return total, None, f'고유 {len(known)}개 합계 {total:,.0f} (디바인 환율 모름) · 가격 모르는 칸 {len(unknown)}개'
    used = total / div_chaos
    left = budget_div - used
    return total, left, (f'고유 {len(known)}개 합계 {used:.1f} div / 예산 {budget_div:g} div → 남은 {left:.1f} div '
                         f'(가격 모르는 칸 {len(unknown)}개는 거래소에서 확인)')


def save_rules(path, rules: Rules):
    path.write_text(json.dumps(rules.__dict__, ensure_ascii=False, indent=1), encoding='utf-8')
