"""Turn the research recipes that have a recorded real craft into coach recipes (data/recipes_101.json).

    python tools/import_real_recipes.py <research>/crafting-1.0.1

Source: branch research/crafting-1.0.1 (data/recipes.json entries with evidence_basis = real_craft, steps from
data/templates.json, links from data/cases.json). The research files are never changed: fixes live in
tools/recipes_101_fixes.json (each with a reason and a source) and the coach's own rule check
(poe2coach.craft.recipe_check) runs on every step before a recipe is written. Recipes the coach already had stay.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import datastore                      # noqa: E402
from poe2coach.craft import recipe_check            # noqa: E402

OUT = ROOT / 'app' / 'poe2coach' / 'data' / 'recipes_101.json'
FIXES = Path(__file__).with_name('recipes_101_fixes.json')

SLOT = {'ring': ('Ring', '반지'), 'amulet': ('Amulet', '목걸이'), 'belt': ('Belt', '허리띠'),
        'body_armour': ('Body Armour', '갑옷'), 'boots': ('Boots', '장화'), 'gloves': ('Gloves', '장갑'),
        'helmet': ('Helmet', '투구'), 'bow': ('Bow', '활'), 'dagger': ('Dagger', '단검'),
        'one_hand_sword': ('One Hand Sword', '한손 검'), 'two_hand_sword': ('Two Hand Sword', '양손 검'),
        'two_hand_mace': ('Two Hand Mace', '양손 철퇴'), 'spear': ('Spear', '창'), 'sceptre': ('Sceptre', '셉터'),
        'staff': ('Staff', '지팡이'), 'quarterstaff': ('Quarterstaff', '육척봉'), 'jewel': ('Jewel', '주얼')}
LEVEL = {'low': ('r101_low', '저자본'), 'mid': ('r101_mid', '중자본'), 'high': ('r101_high', '고자본'),
         'mirror': ('r101_mirror', '미러급')}
QUALITY = {'weapon': 'whetstone', 'armour': 'scrap', 'jewellery': 'catalyst', 'jewel': 'catalyst'}
GENERIC = {'crafted': '완벽한 에센스·합금', 'rune': '룬', 'bloodvial': '피 약병', 'catalyst': '촉매제',
           'quality_currency': '품질 재화', 'lord_omen': '군주 징조'}
# alternative ways whose key rule the coach does not accept (research section 5 / coach rules)
ALT_DROP = {'T38': '마법 아이템에 징표를 찍는 방법: 자료가 갈리고(된다 3곳, 희귀만 2곳) 코치 규칙은 희귀에만 찍어요'}


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


class Names:
    """English item names -> coach ids (glossary / ess:) and the Korean shown."""

    def __init__(self, app):
        self.gl = {v['en'].casefold(): k for k, v in app['glossary'].items() if v.get('en')}
        self.es = {v['en'].casefold(): k for k, v in app['essences'].items()}
        self.extra_gl, self.extra_es = {}, {}

    def one(self, en):
        en = re.sub(r'\s*\((?:선택|2칸일 때)\)\s*$', '', en).strip()
        en = re.sub(r'\([^)]*\)$', '', en).strip()
        key = en.casefold()
        if key in self.gl:
            return self.gl[key]
        if key in self.es:
            return 'ess:' + self.es[key]
        ko = datastore.ko_name(en) or en
        if 'essence' in key or key.endswith('alloy'):
            k = 'x101_' + slug(en)
            self.extra_es[k] = {'kr': ko, 'en': en}
            return 'ess:' + k
        k = 'x101_' + slug(en)
        self.extra_gl[k] = {'kr': ko, 'en': en}
        return k

    def ids(self, text):
        parts = re.split(r'\s+또는\s+|\s+/\s+', text)
        return [self.one(p) for p in parts if re.match(r'[A-Z]', p.strip())]

    def ko(self, item_id):
        if item_id.startswith('ess:'):
            k = item_id[4:]
            return (self.extra_es.get(k) or {}).get('kr') or k
        return (self.extra_gl.get(item_id) or {}).get('kr') or item_id


def resolve(token, r, names, app, kind):
    """'{exalt}' -> (ids, Korean text)."""
    m = re.fullmatch(r'\{(\w+)\}', token.strip())
    if not m:
        ids = names.ids(token)
        return ids, ', '.join(_ko(i, names, app) for i in ids) or token
    k = m.group(1)
    p = r.get('params', {})
    if k in p:
        ids = names.ids(p[k])
        return ids, (p.get(k + '_ko') or ', '.join(_ko(i, names, app) for i in ids) or p[k])
    if k == 'crafted' and r.get('crafted_options'):
        ids = [names.one(c['name']) for c in r['crafted_options']]
        return ids, ' 또는 '.join(c.get('ko') or c['name'] for c in r['crafted_options'])
    if k == 'quality_currency':
        q = QUALITY.get(kind, 'catalyst')
        return [q], app['glossary'][q]['kr']
    if k == 'catalyst':
        return ['catalyst'], app['glossary']['catalyst']['kr']
    return [], GENERIC.get(k, k)


def _ko(item_id, names, app):
    if item_id.startswith('ess:'):
        e = app['essences'].get(item_id[4:])
        return e['kr'] if e else names.ko(item_id)
    g = app['glossary'].get(item_id)
    return g['kr'] if g else names.ko(item_id)


def no_ids(text, tpl):
    """'T03(제왕)으로' / 'T04/T05로' -> the template's Korean name (ids are research bookkeeping)."""
    by = {k.split('_')[0]: v['name_ko'] for k, v in tpl.items()}
    text = re.sub(r'(?<![A-Za-z0-9_])(T\d\dR?)\(([^)]*)\)', lambda m: m.group(2), text)
    return re.sub(r'(?<![A-Za-z0-9_])T\d\dR?(?![A-Za-z0-9_])', lambda m: f'「{by.get(m.group(0), m.group(0))}」', text)


# steps done once per item: the crafted slot (Breach, essences, alloys, Astrid), the fracture, the abyss mark.
# A template met again later in a route (T14 > T07 > T14) gives only what is left to do there.
ONCE_OPS = {'breach', 'magic_essence', 'crafted', 'crafted_check', 'astrid', 'abyss', 'fracture', 'fracture_count',
            'buy', 'decide'}


def occurrence_steps(route, tpl):
    """[(template id, [steps])] in route order. A template that appears again keeps every repeatable step
    (exalt fill, catalyst, repair ...); its first appearance stops after its once-only step when the later one
    carries the rest (Breach before the chaos loop, catalyst + exalt after it)."""
    out, done = [], set()
    for i, tid in enumerate(route):
        steps = tpl[tid]['steps']
        again_later = tid in route[i + 1:]
        if tid in done:
            pick = [s for s in steps if s['op'] not in ONCE_OPS]
        elif again_later and any(s['op'] in ONCE_OPS for s in steps):
            last_once = max(k for k, s in enumerate(steps) if s['op'] in ONCE_OPS)
            pick = steps[:last_once + 1]
        else:
            pick = list(steps)
        done.add(tid)
        out.append((tid, pick))
    return out


OPPOSITE = '그 쪽이 이미 꽉 찼으면 반대쪽 1칸을 비워요.'
SIDE_KO = {'prefix': '접두', 'suffix': '접미'}


def one_side_lord(text, r):
    """A must-have desecrated mod that rolls on one side only (e.g. Kurgal spell damage = prefix): a free slot on
    the other side is no progress, so the generic "full -> empty the other side" line is replaced (review 5695eaf)."""
    sides = {t.get('side') for t in r['targets'] if t.get('required') and t.get('source') == 'desecrated'}
    if len(sides) != 1 or not sides <= set(SIDE_KO):
        return text
    side = SIDE_KO[sides.pop()]
    other = SIDE_KO['suffix' if side == '접두' else 'prefix']
    if OPPOSITE in text:
        text = text.replace(OPPOSITE, f'꼭 필요한 훼손 옵션은 {side}에만 붙어요: {side} 1칸을 비워 두고 {side}를 끝까지 채우지 '
                                      f'마세요. {side}가 이미 꽉 찼고 그 옵션이 없으면 {other}를 비워도 소용없어요 '
                                      f'(그 옵션은 {other}에 안 붙어요): 「한쪽만 고치기」로 {side} 1칸을 안전하게 비울 수 있을 때만 계속하고, 아니면 여기서 쓰거나, 사거나, 새 베이스로 가요.')
    text = text.replace('붙일 쪽을 강령술 징조로 고정해요.', f'{side} 쪽을 강령술 징조로 고정해요 (꼭 필요한 훼손 옵션은 {side}에만 붙어요).')
    return text


def steps_for(route, r, tpl, names, app, kind, sources):
    out = []
    for tid, picked in occurrence_steps(route, tpl):
        t = tpl[tid]
        first = True
        for s in picked:
            text = s['do']
            use, omen = [], []
            for tok in s.get('uses', []):
                ids, ko = resolve(tok, r, names, app, kind)
                use += ids
                text = text.replace(tok, ko)
            for tok in s.get('omens', []):
                ids, ko = resolve(tok, r, names, app, kind)
                omen += ids
            text = re.sub(r'\{(\w+)\}', lambda m: resolve(m.group(0), r, names, app, kind)[1], text)
            text = one_side_lord(text, r)
            if s['op'] == 'optional' or text.startswith('(선택'):
                text = text if text.startswith('(') else '(선택) ' + text
            step = {'do': (t['name_ko'] + ': ' if first else '') + text, 'use': use, 'omen': omen,
                    'status': {'official': 'confirmed_if', 'game_text': 'confirmed_if'}.get(t['rule_status'], 'luck'),
                    'template': tid, 'op': s['op'], 'rule_status': t['rule_status'], 'source': sources}
            if s.get('on_success'):
                step['on_success'] = s['on_success']
            fails = [f"{f['if']} → {f['then']}" for f in s.get('on_fail', [])]
            if fails:
                step['on_fail'] = ' / '.join(fails)
            if s.get('can_lose') and s['can_lose'] != '없음':
                step['possible_losses'] = s['can_lose']
            if t.get('unconfirmed') and first:
                step['unconfirmed'] = t['unconfirmed']
            for k in ('do', 'on_success', 'on_fail', 'possible_losses'):
                if k in step:
                    step[k] = no_ids(step[k], tpl)
            out.append(step)
            first = False
    return out


def main(argv):
    src = Path(argv[0])
    rec = json.loads((src / 'data/recipes.json').read_text(encoding='utf-8'))
    tpl = {t['id']: t for t in json.loads((src / 'data/templates.json').read_text(encoding='utf-8'))['templates']}
    cases = {c['id']: c for c in json.loads((src / 'data/cases.json').read_text(encoding='utf-8'))['cases']}
    fixes = json.loads(FIXES.read_text(encoding='utf-8'))
    app = datastore.load('recipes.json')
    names = Names(app)
    real = [r for r in rec['recipes'] if r.get('evidence_basis') == 'real_craft']
    out, excluded, corrections, dropped = [], [], [], []
    unconfirmed = set(fixes['unconfirmed_methods'])
    for r in real:
        text = json.dumps(r, ensure_ascii=False)
        hit = sorted(m for m in unconfirmed if re.search(r'\b' + m + r'(_|\b)', text))
        if hit:
            excluded.append({'id': r['id'], 'why': '확인 안 된 방법을 써요: ' + ', '.join(hit)})
            continue
        stype, slot_kr = SLOT[r['slot']]
        kind = recipe_check.slot_kind(stype)
        bases = [b['name'] for b in r.get('base_candidates', [])]
        for fx in fixes['remove_bases']:
            if r['id'] in fx['recipes']:
                for b in fx['bases']:
                    if b in bases:
                        bases.remove(b)
                        corrections.append({'recipe': r['id'], 'what': f'베이스 {b} 뺌', 'why': fx['why'],
                                            'source': fx['source']})
        refs = []
        for kind_ev in ('real_craft',):
            for cid in r['evidence'].get(kind_ev, []):
                c = cases.get(cid)
                if c:
                    refs.append({'case': cid, 'title': c['title'], 'url': c['source']['url'],
                                 'date': c['source'].get('published')})
        sources = ' / '.join(f"{x['title']} ({x['url']})" for x in refs)
        lvl_id, lvl_ko = LEVEL[r['level']]
        targets = [t for t in r['targets'] if t.get('required')]
        nice = [t for t in r['targets'] if not t.get('required')] + r.get('optional_targets', [])
        steps = steps_for(r['route'], r, tpl, names, app, kind, sources)
        alts = []
        main_ids = {x.split('_')[0] for x in r['route']}
        for a in r.get('alternative_routes', []):
            ids = {x.split('_')[0] for x in a['route']}
            why = next((ALT_DROP[i] for i in ids if i in ALT_DROP), None)
            if not why and 'T10' in ids and 'T09' in main_ids:
                why = '분열의 오브로 잠근 아이템엔 제련의 징표를 못 찍어요 (poe2db Forgemarks)'
            if why:
                dropped.append({'recipe': r['id'], 'route': a['route'], 'why': why})
                continue
            alts.append({'when': no_ids(a['when'], tpl), 'route': [tpl[x]['name_ko'] for x in a['route']]})
        cost = r.get('cost') or {}
        est = ''
        if cost.get('one_pass_divine') is not None:
            est = f"1회 재료 약 {cost['one_pass_divine']:g} div"
            if cost.get('unpriced'):
                est += ' + 값 없는 재료 ' + ', '.join(_ko(names.one(u), names, app) for u in cost['unpriced'])
        snap = (cost.get('price_snapshot') or '')[:10]
        ilvl = int(r['start'].get('item_level_min') or 1)
        ex = []
        for b in bases:
            ko = datastore.ko_name(b)
            ex.append(f'{ko} ({b})' if ko else b)
        app_r = {
            'id': 'r101_' + r['id'].replace('.', '_'),
            'slot': stype, 'slot_kr': slot_kr,
            'archetype': f"{r['purpose_ko']} · {lvl_ko} (실제 제작 기록)",
            'builds': [r['purpose_ko']],
            'base': {'examples': ex, 'ilvl_min': ilvl, 'ilvl_ideal': r['start'].get('item_level_ideal') or ilvl,
                     'why': r.get('base_note', '')},
            'targets': {'must': [t['ko'] for t in targets], 'nice': [t['ko'] for t in nice]},
            'warnings': list(fixes['notes']) + ([f'이 제작법 재료값은 {snap} 시세예요.'] if snap else []),
            'confidence': '실제 제작 기록 있음 (우리가 게임에서 해 본 건 아님)',
            'routes': [{'route': lvl_id, 'name_kr': f'{lvl_ko} (실제 기록)', 'est_cost': est, 'price_date': snap,
                        'steps': steps}],
            'alternatives': alts,
            'buy_instead_if': no_ids(r.get('buy_instead_if', ''), tpl),
            'stop_rule': no_ids(r.get('stop_rule', ''), tpl),
            'odds': '미확인',
            'evidence': refs,
            'r101': {'research_id': r['id'], 'base_type': stype, 'bases': bases,
                     'targets': [{k: t[k] for k in ('group', 'group_by_class', 'side', 'source', 'min_mod_level', 'ko')
                                  if t.get(k) is not None} for t in targets],
                     'route': r['route'], 'params': r.get('params', {})},
        }
        for w in fixes['warnings']:
            if r['id'] in w['recipes']:
                app_r['warnings'].append(w['text'])
                corrections.append({'recipe': r['id'], 'what': '주의 문구 더함: ' + w['text'], 'why': w['why'],
                                    'source': w['source']})
        # bases of this kind that can't do the recipe for a known reason (not just "not on the suggested list")
        blocked = {}
        for fx in fixes['remove_bases']:
            if r['id'] in fx['recipes']:
                blocked.update({b: fx['why'] for b in fx['bases']})
        for name in recipe_check.bases_of(stype):
            if name not in blocked:
                why = recipe_check.base_problem(name, app_r['r101']['targets'])
                if why:
                    blocked[name] = why
        app_r['r101']['blocked'] = blocked
        fixed, problems = recipe_check.check_and_fix(app_r)
        corrections += [dict(c, recipe=r['id']) for c in fixed]
        if problems:
            excluded.append({'id': r['id'], 'why': '코치 규칙과 안 맞음: ' + ' / '.join(problems)})
            continue
        out.append(app_r)
    doc = {'source': fixes['source'], 'notes': fixes['notes'], 'research_fixes': fixes['research_fixes'],
           'count': len(out), 'excluded': excluded, 'corrections': corrections, 'dropped_alternatives': dropped,
           'glossary': names.extra_gl, 'essences': names.extra_es, 'recipes': out}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(len(real), 'real-craft recipes;', len(out), 'written;', len(excluded), 'left out;',
          len(corrections), 'corrections;', len(dropped), 'alternatives dropped')
    for e in excluded:
        print('  left out', e['id'], e['why'])


if __name__ == '__main__':
    main(sys.argv[1:])
