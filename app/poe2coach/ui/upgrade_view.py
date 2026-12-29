"""목표 vs 내 것 window (내 빌드 tab): the loaded build is the target, my registered gear/jewels/gems and my read tree
are mine. Pictures first: my equipment window with gold step numbers on slots worth changing and a green tick on
slots that can stay; gems as dots; the tree as two counts. Numbers come from PoB2 (gear) or a plain compare."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .common import COLORS, FONT, FONT_B, px, run_bg, button
from .paperdoll import Paperdoll, JewelStrip
from ..build import pob_code

GEM_ST = {'ok': ('●', '#6fd08c', '있음'), 'low': ('▲', '#f0b050', '레벨 낮음'), 'missing': ('✕', '#e06060', '없음'),
          'unknown_level': ('?', '#9aa3b2', '레벨 확인 필요'), 'extra': ('＋', '#8fb3ff', '빌드에 없음')}
RES_KO = {'FireResist': '화염', 'ColdResist': '냉기', 'LightningResist': '번개', 'ChaosResist': '카오스'}


def _sgn(v, unit='%'):
    return f'{v:+.0f}{unit}' if abs(v) >= 1 else f'{v:+.1f}{unit}'


def gain_text(r) -> str:
    """'DPS +12% · 생존 +3% · 생명력 +40 · 화염 저항 -8' (only what changes)."""
    parts = []
    if r.dps_pct is not None and abs(r.dps_pct) >= 0.5:
        parts.append(f'DPS {_sgn(r.dps_pct)}')
    if r.ehp_pct is not None and abs(r.ehp_pct) >= 0.5:
        parts.append(f'생존 {_sgn(r.ehp_pct)}')
    if r.life and abs(r.life) >= 1:
        parts.append(f'생명력 {r.life:+.0f}')
    if r.es and abs(r.es) >= 1:
        parts.append(f'보호막 {r.es:+.0f}')
    for k, v in r.res.items():
        parts.append(f'{RES_KO.get(k, k)} 저항 {v:+.0f}')
    return ' · '.join(parts) or '차이 거의 없음'


def summary_lines(calc_ok, ups, keep, unknown, compared):
    """The verdict lines under the step cards. "Nothing to change" only when every compared slot was really
    calculated and came out keep (review 1b5730c: a failed run must never read as a good result)."""
    out = []
    if not calc_ok:
        return out
    if not compared:
        out.append(('비교할 칸이 없어요: 목표 빌드에도 있는 칸에 내 장비를 등록하면 비교해요.', COLORS['dim']))
    elif not ups and not unknown:
        out.append((f'비교한 {len(keep)}칸은 모두 목표 템보다 같거나 좋아요. 바꿀 장비가 없어요.', '#6fd08c'))
    elif not ups:
        out.append((f'확실히 좋아지는 칸은 없어요. 다만 {len(unknown)}칸은 계산을 못 해서 아직 몰라요.', '#f0b050'))
    if unknown:
        out.append(('계산 못 한 칸 (확인 필요): ' + ', '.join(UpgradeView._slot_ko(r.slot) for r in unknown),
                    '#f0954a'))
    return out


class _Text:
    def __init__(self, text):
        self.text = text


class UpgradeView(tk.Toplevel):
    def __init__(self, master, state):
        super().__init__(master)
        self.state = state
        self.title('목표 vs 내 것')
        self.configure(bg=COLORS['bg'])
        self.geometry(f'{px(1180)}x{px(760)}')
        head = tk.Frame(self, bg=COLORS['bg'])
        head.pack(fill='x', padx=12, pady=(10, 4))
        tk.Label(head, text='목표 vs 내 것', bg=COLORS['bg'], fg=COLORS['gold'], font=(FONT[0], 14, 'bold')).pack(side='left')
        self.who = tk.Label(head, text='', bg=COLORS['bg'], fg=COLORS['dim'], font=FONT)
        self.who.pack(side='left', padx=10)
        button(head, '다시 계산', self.refresh).pack(side='right')
        tk.Label(self, text='불러온 빌드는 방향을 잡는 목표예요. 내 장비·쥬얼·젬·트리와 다른 곳을 보여주고, 바꾸면 실제로 '
                            '얼마나 좋아지는지(PoB2) 큰 순서로 번호를 매겨요. 내 것이 같거나 더 좋으면 ✓ 그대로 둬도 돼요.',
                 bg=COLORS['bg'], fg=COLORS['dim'], font=(FONT[0], 9), wraplength=px(1140), justify='left').pack(
            anchor='w', padx=12)
        body = tk.Frame(self, bg=COLORS['bg'])
        body.pack(fill='both', expand=True, padx=12, pady=6)
        left = tk.Frame(body, bg=COLORS['bg'])
        left.pack(side='left', fill='y')
        tk.Label(self, text='계산 기준: 목표 빌드의 젬·패시브 + 내가 등록한 장비·쥬얼 (등록 안 한 칸은 목표 템). '
                            '내 캐릭터를 그대로 잰 값은 아니에요. 젬·트리 차이는 아래 표로만 보여줘요.',
                 bg=COLORS['bg'], fg='#f0b050', font=(FONT[0], 9), wraplength=px(1140), justify='left').pack(
            anchor='w', padx=12, before=body)
        tk.Label(left, text='장비 (내 것 기준) · 금색 번호 = 먼저 바꿀 곳 · ✓ = 그대로', bg=COLORS['bg'], fg=COLORS['fg'],
                 font=FONT_B).pack(anchor='w')
        self.doll = Paperdoll(left, width=px(430), height=px(330))
        self.doll.pack(anchor='w')
        self.jewels = JewelStrip(left, width=px(430))
        self.jewels.pack(anchor='w')
        self.tree_box = tk.Frame(left, bg=COLORS['panel'], padx=10, pady=8)
        self.tree_box.pack(fill='x', pady=(8, 0))
        right = tk.Frame(body, bg=COLORS['bg'])
        right.pack(side='left', fill='both', expand=True, padx=(14, 0))
        tk.Label(right, text='먼저 할 것 (바꾸면 좋아지는 순서)', bg=COLORS['bg'], fg=COLORS['fg'], font=FONT_B).pack(anchor='w')
        self.steps = tk.Frame(right, bg=COLORS['bg'])
        self.steps.pack(fill='x')
        tk.Label(right, text='젬 (빌드 젬 ↔ 내 젬)', bg=COLORS['bg'], fg=COLORS['fg'], font=FONT_B).pack(anchor='w',
                                                                                                    pady=(10, 0))
        self.gem_cv = tk.Canvas(right, bg=COLORS['panel'], highlightthickness=0, height=px(260))
        self.gem_cv.pack(fill='both', expand=True)
        self.refresh()

    # ------------------------------------------------------------------ data
    def refresh(self):
        from .. import upgrade_plan as U, my_gems, my_tree_store
        st = self.state
        target = getattr(st, 'target_xml', None) or st.build_xml
        if not target:
            self.who.configure(text='빌드를 먼저 불러와 주세요 (내 빌드 탭).')
            return
        s = pob_code.summary(target)
        self.who.configure(text=f'목표: {getattr(st.build, "class_name", "") or s.class_name} · 레벨 {s.level}')
        try:
            mine_gems = my_gems.load()
        except Exception:                                   # noqa: BLE001
            mine_gems = {}
        self._draw_gems(U.gems(s, mine_gems), bool(mine_gems))
        tree, my_nodes = None, set()
        try:
            tree = st.get_tree()
            pp = st.app.pages.get('패시브 길') if getattr(st, 'app', None) else None
            key = pp.tree_key() if pp is not None else None
            my_nodes = my_tree_store.load(key) if key else set()
            my_sets = my_tree_store.load_sets(key) if key else None
        except Exception:                                   # noqa: BLE001
            my_sets = None
        self._draw_tree(U.passives(tree, s.nodes, my_nodes, getattr(s, 'weapon_sets', None), my_sets))
        self._steps_msg('PoB2로 계산 중... (장비 칸마다 한 번)')
        try:
            eng = st.engine()
        except Exception:                                   # noqa: BLE001
            eng = None
        run_bg(self, lambda: U.gear(eng, target), self._gear_done,
               fail=lambda m: self._steps_msg(f'계산 못 함: {str(m)[:120]}'), state=st)

    # ------------------------------------------------------------------ gear
    def _steps_msg(self, text):
        for w in self.steps.winfo_children():
            w.destroy()
        tk.Label(self.steps, text=text, bg=COLORS['bg'], fg=COLORS['dim'], font=FONT).pack(anchor='w')

    def _gear_done(self, res):
        from .. import gear_store
        from ..items import reader
        g = gear_store.load()
        items, jrows = {}, []
        for slot, v in g.items():
            try:
                text = reader.english_for_pob(reader.read(v['text']))
            except Exception:                               # noqa: BLE001
                continue
            if slot.startswith('Jewel '):
                jrows.append((slot, _Text(text), not slot.startswith('Jewel ?')))
            else:
                items[slot] = _Text(text)
        rank, steps, marks, notes = 0, {}, {}, {}
        for r in res['slots']:
            if r.verdict in ('upgrade', 'mixed'):
                rank += 1
                if not r.jewel:
                    steps[r.slot] = [(rank, COLORS['gold'] if r.verdict == 'upgrade' else '#f0954a')]
            elif r.verdict == 'keep' and not r.jewel:
                marks[r.slot] = [('✓', '#6fd08c', '유지')]
            if not r.jewel:
                notes[r.slot] = self._slot_notes(r)
        self.doll.steps, self.doll.marks, self.doll.notes = steps, marks, notes
        self.doll.set(items)
        self.jewels.set(jrows)
        for w in self.steps.winfo_children():
            w.destroy()
        if not res['mine']:
            self._steps_msg('PoB2 계산 엔진이 없어서 장비 차이는 계산하지 못했어요 (설정 → 정보 → PoB2 계산 엔진).')
        ups = [r for r in res['slots'] if r.verdict in ('upgrade', 'mixed')]
        keep = [r for r in res['slots'] if r.verdict == 'keep']
        for i, r in enumerate(ups[:6], 1):
            self._step_card(i, r)
        unknown = [r for r in res['slots'] if r.verdict == 'unknown']
        compared = [r for r in res['slots'] if r.verdict != 'no_target']
        for line, col in summary_lines(bool(res['mine']), ups, keep, unknown, compared):
            tk.Label(self.steps, text=line, bg=COLORS['bg'], fg=col, font=FONT, wraplength=px(680),
                     justify='left').pack(anchor='w')
        if keep:
            tk.Label(self.steps, text='✓ 그대로 둬도 돼요: ' + ', '.join(self._slot_ko(r.slot) for r in keep),
                     bg=COLORS['bg'], fg='#6fd08c', font=(FONT[0], 9), wraplength=px(680), justify='left').pack(
                anchor='w', pady=(4, 0))
        if res['unregistered']:
            tk.Label(self.steps, text=f'등록 안 한 칸 {len(res["unregistered"])}개 (목표 템으로 계산했어요): '
                     + ', '.join(self._slot_ko(s) for s in res['unregistered'][:10]),
                     bg=COLORS['bg'], fg=COLORS['dim'], font=(FONT[0], 9), wraplength=px(680), justify='left').pack(
                anchor='w', pady=(2, 0))
        part = gear_store.partial()
        if part:
            tk.Label(self.steps, text='번역 못 한 옵션이 있는 칸 (그 줄은 계산에서 빠져서 숫자는 참고값): '
                     + ', '.join(f'{self._slot_ko(k)} {n}줄' for k, n in part.items()),
                     bg=COLORS['bg'], fg='#f0954a', font=(FONT[0], 9), wraplength=px(680), justify='left').pack(anchor='w')
        nt = [r for r in res['slots'] if r.verdict == 'no_target']
        if nt:
            tk.Label(self.steps, text='목표 빌드엔 이 칸이 비어 있어요: ' + ', '.join(self._slot_ko(r.slot) for r in nt),
                     bg=COLORS['bg'], fg=COLORS['dim'], font=(FONT[0], 9)).pack(anchor='w')

    @staticmethod
    def _slot_ko(slot):
        if slot.startswith('Jewel '):
            return '쥬얼'
        return pob_code.SLOT_KO.get(slot, slot)

    def _slot_notes(self, r):
        if r.verdict == 'keep':
            return [(f'목표 템({r.target or "?"})으로 바꿔도: {gain_text(r)}', 'body'), ('내 것 그대로 둬도 돼요', 'good')]
        if r.verdict in ('upgrade', 'mixed'):
            return [(f'목표 템({r.target or "?"})으로 바꾸면: {gain_text(r)}', 'good' if r.verdict == 'upgrade' else 'warn')]
        if r.verdict == 'no_target':
            return [('목표 빌드엔 이 칸이 비어 있어요', 'body')]
        return [('계산 못 함 (확인 필요)', 'warn')]

    def _step_card(self, i, r):
        col = COLORS['gold'] if r.verdict == 'upgrade' else '#f0954a'
        f = tk.Frame(self.steps, bg=COLORS['panel'], padx=8, pady=5)
        f.pack(fill='x', pady=2)
        tk.Label(f, text=str(i), bg=col, fg='#111', font=(FONT[0], 11, 'bold'), width=2).pack(side='left', padx=(0, 8))
        box = tk.Frame(f, bg=COLORS['panel'])
        box.pack(side='left', fill='x', expand=True)
        tk.Label(box, text=f'{self._slot_ko(r.slot)}: {r.mine or "내 템"} → {r.target or "목표 템"}', bg=COLORS['panel'],
                 fg=COLORS['fg'], font=FONT_B, anchor='w').pack(fill='x')
        tk.Label(box, text=gain_text(r) + ('  (좋아지는 것과 나빠지는 것이 같이 있어요)' if r.verdict == 'mixed' else ''),
                 bg=COLORS['panel'], fg=col, font=(FONT[0], 9), anchor='w').pack(fill='x')

    # ------------------------------------------------------------------ gems / tree
    def _draw_gems(self, groups, have_any):
        c = self.gem_cv
        c.delete('all')
        y = px(8)
        if not have_any:
            c.create_text(px(10), y, anchor='nw', fill=COLORS['dim'], font=(FONT[0], 9),
                          text='등록한 내 젬이 없어요. 아이템 평가 탭에서 "내 장비 등록"을 켜고 게임에서 젬에 F7.')
            y += px(22)
        from .. import datastore
        ko = datastore.gem_names_now()
        for title, rows in groups:
            c.create_text(px(10), y, anchor='nw', fill=COLORS['gold'], font=(FONT[0], 9, 'bold'), text=ko.get(title, title))
            y += px(18)
            x = px(14)
            for name, tlv, mlv, st, support in rows:
                glyph, col, word = GEM_ST[st]
                if st == 'extra' or support:
                    lv = ''
                elif st == 'missing':
                    lv = f' (목표 {tlv})'
                else:
                    lv = f' {mlv}/{tlv}' if mlv is not None else f' ?/{tlv}'
                label = f'{glyph} {name}{lv}'
                t = c.create_text(x, y, anchor='nw', fill=col if st != 'ok' else COLORS['fg'],
                                  font=(FONT[0], 9 if support else 9, 'normal' if support else 'bold'), text=label)
                bb = c.bbox(t)
                c.create_text(x, y, anchor='nw', fill=col, font=(FONT[0], 9, 'bold'), text=glyph)
                x = bb[2] + px(14)
                if x > int(c.winfo_reqwidth() or px(650)) - px(20):
                    x = px(14)
                    y += px(18)
            y += px(22)
        c.create_text(px(10), y, anchor='nw', fill=COLORS['dim'], font=(FONT[0], 8),
                      text='● 있음 (내 레벨/목표 레벨)  ▲ 레벨 낮음  ✕ 없음  ? 레벨 확인 필요  ＋ 빌드에 없는 내 젬 · 젬 레벨은 계산에 안 넣었어요')
        c.configure(scrollregion=(0, 0, 0, y + px(20)))

    def _draw_tree(self, p):
        for w in self.tree_box.winfo_children():
            w.destroy()
        tk.Label(self.tree_box, text='패시브 트리 (목표 ↔ 게임에서 읽은 내 트리)', bg=COLORS['panel'], fg=COLORS['gold'],
                 font=FONT_B).pack(anchor='w')
        if not p['known']:
            tk.Label(self.tree_box, text='내 트리를 아직 안 읽었어요. 게임에서 패시브 트리를 열고 F6.', bg=COLORS['panel'],
                     fg=COLORS['dim'], font=(FONT[0], 9)).pack(anchor='w')
            return
        tk.Label(self.tree_box, text=f'목표에서 아직 안 찍은 노드 {p["missing"]}개 · 목표에 없는 내 노드 {p["extra"]}개',
                 bg=COLORS['panel'], fg=COLORS['fg'], font=FONT).pack(anchor='w')
        if p['missing_named']:
            tk.Label(self.tree_box, text='찍을 주요 노드: ' + ', '.join(p['missing_named'][:8]), bg=COLORS['panel'],
                     fg='#f0b050', font=(FONT[0], 9), wraplength=px(420), justify='left').pack(anchor='w')
        if p['extra_named']:
            tk.Label(self.tree_box, text='목표에 없는 내 주요 노드: ' + ', '.join(p['extra_named'][:6]), bg=COLORS['panel'],
                     fg=COLORS['dim'], font=(FONT[0], 9), wraplength=px(420), justify='left').pack(anchor='w')
        ss = p.get('sets')
        if ss is None:
            if p.get('target_split'):
                tk.Label(self.tree_box, text='무기 세트 I·II: 내 트리를 아직 안 나눠서 세트별 비교는 못 해요 '
                         '(패시브 트리 창 → "무기 세트 나누기")', bg=COLORS['panel'], fg=COLORS['dim'],
                         font=(FONT[0], 9), wraplength=px(420), justify='left').pack(anchor='w')
            return
        row = tk.Frame(self.tree_box, bg=COLORS['panel'])
        row.pack(anchor='w', pady=(2, 0))
        for ws, col, name in (('1', '#e8433a', '무기 I'), ('2', '#a5d13c', '무기 II')):
            x = ss[ws]
            tk.Label(row, text=f'{name}: 목표 {x["target"]} · 내 것 {x["mine"]}'
                     + (f' · 더 찍을 것 {x["missing"]}' if x['missing'] else '')
                     + (f' · 목표에 없음 {x["extra"]}' if x['extra'] else ''),
                     bg=COLORS['panel'], fg=col, font=(FONT[0], 9)).pack(side='left', padx=(0, 10))
        if p.get('moved'):
            tk.Label(self.tree_box, text=f'둘 다 찍었지만 무기 세트가 다른 노드 {p["moved"]}개', bg=COLORS['panel'],
                     fg='#f0b050', font=(FONT[0], 9)).pack(anchor='w')


def open_view(master, state):
    return UpgradeView(master, state)
