"""경로석 탭: F7로 복사한 경로석의 위험 신호등 + 맵 기록으로 그린 티어 사다리 (안정 ★ / 도전 ▲).

그림 먼저 (user 2026-12-22 "텍스트보다 이미지 도식화"): 신호등 · 티어 돌 · 위험 칩, 긴 설명은 마우스를 올리면 나와요.
화면은 읽지 않아요. 경로석 글은 F7(복사 한 번) 또는 "붙여넣기" 버튼(누를 때 클립보드 한 번)으로만 들어와요."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import waystone as W
from ..paths import DATA as _DATA
from .common import COLORS, FONT, FONT_B, FONT_BIG, px, button
from .page_tips import _Scroll, _wrap, _bottom, _chip

BG = COLORS['bg']
PANEL = COLORS['panel']
ROOM_COL = {'free': COLORS['good'], 'swap': '#f0954a', 'unknown': '#8b93a3', None: '#8b93a3'}
ROOM_KR = {'free': '빈칸에 추가', 'swap': '칸 꽉 참: 하나 빼야 함', 'unknown': '빈칸 확인 필요'}
ROOM_TAG = {'free': 'good', 'swap': 'warn', 'unknown': 'body'}
SMALL = (FONT[0], FONT[1] - 1)
LIGHT = {'go': COLORS['good'], 'care': COLORS['warn'], 'stop': COLORS['bad'], 'check': COLORS['dim']}
RING = {'Ring 1': '왼쪽 반지', 'Ring 2': '오른쪽 반지'}
SEV_COL = {3: COLORS['bad'], 2: '#f09a4a', 1: COLORS['warn']}


def paths_data():
    return _DATA


class WaystonePage(ttk.Frame):
    title = '경로석'
    icon = 'waystone'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.text = ''
        self.res = None
        bar = ttk.Frame(self)
        bar.pack(fill='x')
        button(bar, '붙여넣기 (복사한 경로석)', self.paste).pack(side='left')
        self.first = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text='처음 도전하는 보스 지도 (한 단계 더 조심)', variable=self.first,
                        command=self._recheck).pack(side='left', padx=px(12))
        ttk.Label(bar, text='게임에서 경로석에 마우스를 올리고 F7', foreground=COLORS['dim']).pack(side='right')
        self.view = _Scroll(self, self._draw)
        self.view.pack(fill='both', expand=True, pady=(px(6), 0))
        state.on_build(lambda *_a: self._recheck())
        self.bind('<Map>', lambda _e: self.view.redraw())      # map log may have changed while away

    # ------------------------------------------------------------------ input
    def receive(self, text):
        self.text = text or ''
        self._recheck()

    def _recheck(self):
        bs = getattr(self.state, 'build_stats', None)
        stats = (bs.get('stats') if isinstance(bs, dict) else None) or None     # my build's PoB2 numbers, if calculated
        mine = bool(getattr(self.state, 'gear_is_mine', lambda: False)())   # numbers of MY character, not a guide
        self.res = (W.check(self.text, first_boss=self.first.get(), build_fit=W.build_fit(self.state.build_xml),
                            stats=stats, stats_mine=mine) if self.text else None)
        self.view.redraw()

    def paste(self):
        try:
            t = self.clipboard_get()
        except tk.TclError:
            t = ''
        if not W.is_waystone(t):
            self.state.status('클립보드에 경로석이 없어요. 게임에서 경로석에 마우스를 올리고 Ctrl+C 한 다음 눌러 주세요.')
            return
        self.receive(t)

    def refresh(self):
        self.view.redraw()

    @staticmethod
    def profile():
        from .. import loot_store
        return loot_store._profile()

    def stable(self):
        return W.stable_push(self._maps(), self.profile())

    def _maps(self):
        from .. import loot_store
        lg = self.state.settings.league
        return [m for m in loot_store.load().get('maps', []) if not lg or not m.get('league') or m.get('league') == lg]

    # ------------------------------------------------------------------ drawing
    def _draw(self, c, w):
        """One screen at 1280x800 without the wheel (home 1.9.0): empty parts shrink to one chip line, the tier
        shortfall comes right after, the map ladder last (and only when there are maps)."""
        y = px(8)
        has_maps = bool(self.stable().get('table'))
        if self.res:
            y = self._draw_check(c, w, y) + px(16)
        else:                                            # empty check/ladder = chips on the title row
            self._strip_args = (has_maps,)
        y = self._draw_gap(c, w, y) + px(16)
        self._strip_args = None
        if has_maps:
            y = self._draw_ladder(c, w, y) + px(16)
        return y

    def _draw_empty_strip(self, c, x, y, has_maps):
        x = self._tipchip(c, x, y + px(12), '● ○ ○  경로석 신호등 (F7)', 'waychip',
                          [('경로석 신호등', 'gold'),
                           ('게임에서 경로석에 마우스를 올리고 F7을 누르면 들어가도 되는지 신호등이 떠요.', 'body'),
                           ('앱에서는 경로석을 Ctrl+C 한 뒤 위의 "붙여넣기".', 'dim')]) + px(8)
        if not has_maps:
            self._tipchip(c, x, y + px(12), '맵 기록 없음', 'mapchip',
                          [('맵 기록으로 본 티어', 'gold'),
                           ('시세 탭에서 판을 기록하면 안정 티어·도전 티어 막대가 여기 생겨요.', 'body')])
        return y + px(26)

    def _tipchip(self, c, x, y, text, tag, rows, col=None):
        """A small framed label with a hover card; returns its right edge."""
        col = col or COLORS['dim']
        t = c.create_text(x + px(8), y, anchor='w', text=text, fill=col, font=SMALL, tags=tag)
        bb = c.bbox(t)
        r = c.create_rectangle(x, bb[1] - px(3), bb[2] + px(8), bb[3] + px(3), fill=PANEL, outline=col, tags=tag)
        c.tag_raise(t, r)
        c.tag_bind(tag, '<Enter>', lambda e: self.view.show_tip(e, rows))
        c.tag_bind(tag, '<Motion>', lambda e: self.view.show_tip(e, rows))
        return bb[2] + px(8)

    # ------------------------------------------------------------------ 목표 티어까지 부족한 것
    def _gap_init(self):
        if getattr(self, 'gap_tier', None) is not None:
            return
        sp = self.stable()
        self.gap_tier = sp.get('push') or 15
        self.gap = None                  # (tier, targets, ref name) after "PoB2로 계산"
        self.gap_ref = tk.StringVar(value='')
        from .paperdoll import Paperdoll
        self.doll = Paperdoll(self.view.c, hover_tip=True, width=px(380), height=px(420))
        self.gap_cb = ttk.Combobox(self.view.c, textvariable=self.gap_ref, state='readonly', width=34)
        # picking another reference hides the old gauges at once, picking the old one back shows them again
        self.gap_cb.bind('<<ComboboxSelected>>', lambda _e: self.view.redraw())
        self.gap_btn = ttk.Button(self.view.c, text='PoB2로 계산', command=self.calc_gap)

    def _ref_choices(self):
        """(label, code) pairs: the coach's own T15 design, then saved builds (PoB codes). Labels are unique, and the
        code itself is the identity a result is pinned to (a re-saved build with the same name is another reference)."""
        from .. import builds_store
        out = [('코치 설계: 데드아이 T15 (10디브)',
                (paths_data() / 'reference' / 'deadeye_t15.code').read_text(encoding='utf-8').strip())]
        seen = {out[0][0]}
        for it in builds_store.items():
            data = builds_store.load(it['id']) or {}
            if data.get('kind') == 'code' and data.get('code'):
                label = f'저장한 빌드: {it.get("name") or it["id"]}'
                if label in seen:
                    label += f' ({it["id"][:6]})'
                seen.add(label)
                out.append((label, data['code']))
        return out

    def calc_gap(self):
        from .. import tier_gap as G
        from .common import run_bg
        st = self.state
        if not st.build_xml:
            st.status('빌드 탭에서 내 빌드를 먼저 불러와 주세요.')
            return
        refs = dict(self._ref_choices())
        name = self.gap_ref.get() if self.gap_ref.get() in refs else next(iter(refs))
        self.gap_ref.set(name)
        tier, xml, code = self.gap_tier, st.build_xml, refs[name]
        self._gap_req = token = getattr(self, '_gap_req', 0) + 1      # only the newest request may answer (review 0aca719)
        # whose numbers: taken now, with the XML (review 6f27c8e), not read again when the answer comes back
        from .. import builds_store
        who = {'mine': bool(st.gear_is_mine()), 'gear': list(getattr(st, 'gear_slots', []) or []),
               'file': st.build_from_file(),
               'bname': (builds_store.current() or {}).get('name') or '불러온 빌드'}

        def work():
            from ..build import pob_code
            eng = st.engine()
            ref_xml = pob_code.decode(code)
            base, ref = eng.evaluate([xml, ref_xml])
            mine, refst = (base or {}).get('stats') or {}, (ref or {}).get('stats') or {}
            if not mine:
                raise RuntimeError('내 빌드를 PoB2로 계산하지 못했어요')
            tg = G.targets(tier, mine, refst, name.split(': ', 1)[-1])
            short = [t for t in tg if t.short]
            tried = G.variants(xml, short) if short else []
            res = eng.evaluate([x for *_r, x in tried]) if tried else []
            G.attach(tg, G.gains(mine, tried, res))
            lad = G.ladder(tier, mine, refst, name.split(': ', 1)[-1])
            return tg, len(tried), {t[0] for t in tried if t[3] == 'swap'}, lad

        def done(r):
            tg, n, full, lad = r
            if token != self._gap_req:
                return                       # an older request finishing late: the newer one owns the screen
            # pinned to exactly what was calculated (review 64455cb): shown only while build, reference and tier match
            if xml != st.build_xml or code != dict(self._ref_choices()).get(self.gap_ref.get()):
                return                       # a late answer for a build/target no longer on screen: keep the newer one
            self.gap = dict(who, tier=tier, tg=tg, name=name, xml=xml, code=code, full=full, ladder=lad)
            st.status(f'{tier}티어 기준 계산 끝 (장비 바꿔 보기 {n}가지를 PoB2로 계산)')
            self.view.redraw()
        def fail(msg):
            if token == self._gap_req:
                from tkinter import messagebox
                messagebox.showwarning('PoB2 계산', msg, parent=self)
        run_bg(self, work, done, fail, state=st, busy=f'{tier}티어 기준으로 PoB2 계산 중...',
               alive=lambda: token == self._gap_req)

    def _draw_gap(self, c, w, y):
        from .. import tier_gap as G
        self._gap_init()
        t = c.create_text(px(12), y + px(12), text='목표 티어까지 부족한 것 (PoB2 계산)', anchor='w', fill=COLORS['gold'],
                          font=FONT_B)
        if getattr(self, '_strip_args', None):
            self._draw_empty_strip(c, c.bbox(t)[2] + px(16), y, *self._strip_args)
        y += px(30)
        # tier chips
        x = px(12)
        for t in range(1, 17):
            on = t == self.gap_tier
            r = c.create_rectangle(x, y, x + px(30), y + px(26), fill=COLORS['gold'] if on else PANEL,
                                   outline=COLORS['gold'] if on else '#3a4252')
            tx = c.create_text(x + px(15), y + px(13), text=str(t), fill='#10141c' if on else COLORS['fg'], font=SMALL)
            for it in (r, tx):
                c.tag_bind(it, '<Button-1>', lambda _e, t=t: self._pick_tier(t))
            x += px(34)
        refs = [n for n, _ in self._ref_choices()]
        if self.gap_ref.get() not in refs:
            self.gap_ref.set(refs[0])
        self.gap_cb.configure(values=refs)
        need = px(70) + self.gap_cb.winfo_reqwidth() + px(10) + self.gap_btn.winfo_reqwidth()
        if x + px(12) + need <= w:                      # same row as the tier chips when it fits
            bx, by = x + px(12), y
        else:
            bx, by = px(12), y + px(34)
        c.create_text(bx, by + px(13), text='목표 빌드', anchor='w', fill=COLORS['dim'], font=SMALL)
        c.create_window(bx + px(64), by + px(1), window=self.gap_cb, anchor='nw')
        c.create_window(bx + px(64) + self.gap_cb.winfo_reqwidth() + px(8), by - px(2), window=self.gap_btn,
                        anchor='nw')
        y = by + px(36)
        g = self.gap
        cur_code = dict(self._ref_choices()).get(self.gap_ref.get())
        if not g or g['tier'] != self.gap_tier:
            msg = (f'{self.gap_tier}티어를 골랐어요. "PoB2로 계산"을 누르면 DPS·생존 게이지와 장비창에 바꿀 칸이 '
                   '표시돼요 (내 빌드를 빌드 탭에서 불러와 둔 상태여야 해요).')
        elif (g['xml'] != self.state.build_xml or g['code'] != cur_code
              or g['mine'] != bool(self.state.gear_is_mine())):
            msg = '계산한 뒤에 내 빌드나 참고 빌드가 바뀌었어요. 예전 숫자는 숨겼어요: "PoB2로 계산"을 다시 눌러 주세요.'
        else:
            msg = None
        if msg:
            c.create_rectangle(px(12), y, w - px(12), y + px(70), fill=PANEL, outline=COLORS['line'])
            _wrap(c, w / 2, y + px(16), msg, w - px(60), FONT, COLORS['dim'])
            return y + px(70)
        tg, refname = g['tg'], g['name']
        y = self._draw_who(c, w, y, g)
        left_w = max(px(380), w - px(420))
        steps = G.plan(tg)
        num = {}                                              # slot -> step numbers, for the equipment picture
        for i, st in enumerate(steps, 1):
            if st[2]:
                num.setdefault(st[2], []).append((i, ROOM_COL[st[5]]))
        gy = self._draw_plan(c, px(12), y, left_w - px(24), steps, unknown=any(t.current is None for t in tg))
        if g.get('ladder'):
            gy = self._draw_ladder_steps(c, px(12), gy + px(4), left_w - px(24), g['ladder'], g['tier'])
        gy = self._draw_gauges(c, px(12), gy + px(8), left_w - px(24), tg, refname)
        # equipment picture: step numbers on the slots, the what-ifs on hover
        doll_x = left_w + px(8)
        from ..build import pob_code
        items = {}
        try:
            items = {slot: it for slot, it in (pob_code.summary(g['xml']).items or {}).items()}
        except Exception:
            pass
        from .paperdoll import SHORT
        from ..craft import moddb
        notes = {}
        for t in tg:
            if not t.short:
                continue
            for slot, v, line, room in t.gains[:3]:
                notes.setdefault(slot, []).append(
                    (f'{G.STATS[t.key][0]} +{G.fmt(v, t.key)} ← {moddb.ko_line(line)} · {ROOM_KR[room]}', ROOM_TAG[room]))
        self.doll.items = items
        self.doll.owner = {slot: g['mine'] or slot in g['gear'] for slot in items}   # my own character = all mine
        self.doll.notes = notes
        self.doll.set_steps(num)
        self.doll.configure(height=px(370))
        c.create_window(doll_x, y, window=self.doll, anchor='nw')
        self._tipchip(c, doll_x + px(10), y + px(382), 'ⓘ 번호·색 기준', 'gapinfo', [
            ('장비 그림 보는 법', 'gold'),
            ('①②③④ = 왼쪽 "먼저 할 것"의 순서. 칸에 마우스를 올리면 그 칸에 붙여 본 옵션과 가상 증가량이 나와요.', 'body'),
            ('오른쪽 위 작은 ✓ = 등록한 내 장비, 빈 동그라미 = 빌드에 들어 있던 장비.', 'body'),
            ('초록 = 빈 접두/접미 칸에 바로 붙일 수 있음.', 'good'),
            ('주황 = 그쪽 칸이 꽉 참: 옵션 하나를 빼야 해요. 뺀 옵션 손실은 계산 안 됨.', 'warn'),
            ('회색 = 빈칸인지 확실하지 않음 (장비 글에서 접두/접미를 다 가려내지 못함).', 'body'),
            ('숫자는 옵션 하나만 더해서 PoB2로 다시 계산한 가상 증가량이에요. 하나 붙이면 다시 계산해 주세요.', 'body'),
            ('게임 규칙 = 원소 저항 상한 75% (기본 목표, 티어 입장 조건은 아님). 참고 비교 = 목표 빌드를 그 티어 피해 '
             '비율로 맞춘 추정이라 필수 조건이 아니고, 다 채워도 실제 클리어·안정 파밍을 보장하지 않아요.', 'body'),
            ('다음 목표까지: 고른 티어 목표를 채웠다고 치고, 그 위 티어에서 더 필요한 양이에요 (이미 모자란 것도 '
             '목표가 오르면 포함).', 'body')])
        return max(gy, y + px(400)) + px(8)

    def _draw_plan(self, c, x, y, width, steps, unknown=False):
        """먼저 할 것 (home 1.9.1 "정신없어"): one card per step, read left to right =
        what is short → which slot → which mod → expected gain. Green = a free place, orange = a mod has to go,
        grey = not sure there is a place (review 466de29)."""
        from .. import tier_gap as G
        from ..craft import moddb
        from .paperdoll import SHORT
        from . import stat_icons
        c.create_text(x, y + px(10), text='먼저 할 것', anchor='w', fill=COLORS['gold'], font=FONT_BIG)
        y += px(26)
        if not steps:
            if unknown:                              # some numbers were not calculated: not a green "all good"
                c.create_text(x, y + px(12), text='? 계산 못 한 숫자가 있어서 다 됐는지 확인 못 했어요', anchor='w',
                              fill=COLORS['dim'], font=FONT_B)
            else:
                c.create_text(x, y + px(12), text='✓ 이 티어는 부족한 게 없어요', anchor='w', fill=COLORS['good'],
                              font=FONT_B)
            return y + px(30)
        ch = px(40)
        for i, (key, gap, slot, line, gain, room) in enumerate(steps, 1):
            name = G.STATS[key][0]
            col = ROOM_COL.get(room, COLORS['dim'])
            c.create_rectangle(x, y, x + width, y + ch, fill=PANEL, outline=COLORS['line'])
            c.create_rectangle(x, y, x + px(4), y + ch, fill=col, outline='')
            r = px(11)
            cx, cy = x + px(18), y + ch / 2
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, outline='')
            c.create_text(cx, cy, text=str(i), fill='#10141c', font=FONT_B)
            stat_icons.draw(c, key, x + px(36), cy - px(13), px(26))
            rule = next((t.status for t in (self.gap or {}).get('tg', []) if t.key == key), '')
            c1 = x + px(70)
            c.create_text(c1, cy - px(8), text=name, anchor='w', fill=COLORS['fg'], font=FONT_B)
            must = rule == 'confirmed'
            c.create_text(c1, cy + px(9), text=f'▼{G.fmt(gap, key)} 부족 · ' + ('기본' if must else '참고'),
                          anchor='w', fill=COLORS['warn'] if must else COLORS['dim'], font=SMALL)
            c2 = x + px(200)
            if slot:
                where = RING.get(slot) or SHORT.get(slot, slot)
                c.create_text(c2, cy - px(8), text='→  ' + where, anchor='w', fill=COLORS['fg'], font=FONT_B)
                c.create_text(c2, cy + px(10), text=moddb.ko_line(line), anchor='w', fill=COLORS['dim'], font=SMALL,
                              width=max(px(120), width - px(200) - px(130)))
                big = f'+{G.fmt(gain, key)}'
                small = {'free': '다 메워짐' if gain >= gap else '예상 증가량',
                         'swap': '가상 · 옵션 하나 빼야 함', 'unknown': '가상 · 빈칸 확인 필요'}[room]
            else:
                c.create_text(c2, cy - px(8), text='→ 그 부위 장비 바꾸기', anchor='w', fill=COLORS['fg'], font=FONT_B)
                c.create_text(c2, cy + px(10), text='붙여 볼 수 있는 옵션 칸이 없어요', anchor='w', fill=COLORS['dim'],
                              font=SMALL)
                big, small = '', ''
            c.create_text(x + width - px(10), cy - px(8), text=big, anchor='e', fill=col, font=FONT_BIG)
            c.create_text(x + width - px(10), cy + px(11), text=small, anchor='e', fill=col, font=SMALL)
            y += ch + px(3)
        return y

    def _draw_ladder_steps(self, c, x, y, width, lad, tier):
        """다음 목표까지: a 1-16 track (green = nothing short with today's numbers, gold ring = the picked tier,
        orange = the next wall) and one line: what to do now, then which tier comes next and what runs short there.
        Click a tier to calculate it."""
        from .. import tier_gap as G
        c.create_text(x, y + px(11), text='다음 목표까지', anchor='w', fill=COLORS['fg'], font=FONT_B)
        wall = (lad.get('wall') or {}).get('tier')
        r, step = px(8), px(21)
        x0 = x + px(104)
        for t in range(1, 17):
            cx, cy = x0 + (t - 1) * step + r, y + px(11)
            st = lad['status'].get(t)
            fill = {'ok': COLORS['good'], 'short': '#3a4252', 'unknown': '#3a4252'}.get(st, '#3a4252')
            if t == wall:
                fill = '#f0954a'
            tag = f'lad{t}'
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=COLORS['gold'] if t == tier else '',
                          width=2, tags=tag)
            c.create_text(cx, cy, text='?' if st == 'unknown' and t != wall else str(t),
                          fill='#10141c' if fill != '#3a4252' else COLORS['dim'],
                          font=(FONT[0], FONT[1] - 3, 'bold'), tags=tag)
            c.tag_bind(tag, '<Button-1>', lambda _e, t=t: self._pick_tier(t))
        reach = lad.get('reach') or 0
        if reach:
            now = f'지금 숫자로 {reach}티어까지 모자란 게 없어요'
        elif lad['status'].get(1) == 'unknown':
            now = '계산 못 한 숫자가 있어서 1티어부터 확인 필요 (? 표시)'
        else:
            now = '지금 숫자로는 1티어부터 모자란 게 있어요'
        unk = lad.get('unknown') or []
        unk_txt = ', '.join(G.STATS[k][0] for k in unk[:3] if k in G.STATS)
        if lad.get('wall'):
            w = lad['wall']
            what = ', '.join(f'{G.STATS[k][0]} +{G.fmt(v, k)} 더' for k, v in w['new'][:3])
            first = f'{tier}티어를 맞추면 다음' if lad['status'].get(tier) != 'ok' else '다음'
            nxt = f'{first} 벽은 {w["tier"]}티어: {what} (눌러서 계산)'
            if unk:
                nxt += f' · {unk_txt}는 계산 안 돼서 빠짐'
        elif unk:                                    # nothing short among measured stats, but some not measured
            nxt = f'{unk_txt} 계산이 안 돼서 다음 단계 판단은 보류예요'
        else:
            nxt = (f'{tier}티어를 맞추면 ' if lad['status'].get(tier) != 'ok' else '') + '16티어까지 새로 모자란 건 없어요'
        if tier >= 16:
            nxt = '16티어가 마지막 단계예요'
        c.create_text(x, y + px(31), text=f'{now} · {nxt}', anchor='w', fill=COLORS['dim'], font=SMALL,
                      width=width)
        return y + px(42)

    def _draw_gauges(self, c, x, y, width, tg, refname):
        """Two groups (home 1.9.1): game rules (resists 75%, must) and the reference comparison (estimates)."""
        rules = [t for t in tg if t.status == 'confirmed']
        rest = [t for t in tg if t.status != 'confirmed']
        for title, sub, lst, must in (('게임 규칙', '원소 저항 상한 75%: 어느 티어든 기본 목표 (입장 조건은 아님)', rules, True),
                                      ('참고 비교', f'{refname.split(": ", 1)[-1]} 기준 추정 · 필수 아님', rest, False)):
            if not lst:
                continue
            h = c.create_text(x, y + px(9), text=title, anchor='w', fill=COLORS['fg'] if must else COLORS['dim'],
                              font=FONT_B)
            c.create_text(c.bbox(h)[2] + px(8), y + px(9), text=sub, anchor='w', fill=COLORS['dim'], font=SMALL)
            y += px(19)
            for t in lst:
                y = self._gauge(c, x, y, width, t, must) + px(2)
            y += px(3)
        return y

    def _draw_who(self, c, w, y, g):
        """Whose numbers these are: 지금 (the loaded build + how many slots are my gear) vs 목표 (the picked build);
        a notice with a button when the numbers are not mine."""
        from .. import gear_store
        from ..build import pob_code
        bname = g['bname'] if len(g['bname']) <= 24 else g['bname'][:23] + '…'
        n_mine, n_reg = len(g['gear']), len(gear_store.load())
        try:
            n_items = len(pob_code.summary(g['xml']).items or {})       # same slots as the tags on the picture
        except Exception:
            n_items = 0
        whose = '내 캐릭터' if g['mine'] else ('가이드 빌드 파일' if g.get('file') else '참고 빌드')
        if g['mine'] and not n_mine:
            gear_line = f'장비 {n_items}칸 모두 내 캐릭터 빌드에 들어 있던 것'
        else:
            gear_line = (f'내 장비 {n_mine}칸 · 나머지 {max(0, n_items - n_mine)}칸은 '
                         + ('빌드 파일 장비(옵션 수치 없음)' if g.get('file') else '빌드에 들어 있던 장비'))
        half = (w - px(36)) / 2
        for i, (title, col, line1, line2) in enumerate((
                ('지금', COLORS['good'] if (g['mine'] or n_mine) else COLORS['warn'], f'{bname} ({whose})',
                 gear_line),
                ('목표', COLORS['gold'], g['name'].split(': ', 1)[-1], f'{g["tier"]}티어 기준으로 맞춘 숫자'))):
            x0 = px(12) + i * (half + px(12))
            c.create_rectangle(x0, y, x0 + half, y + px(40), fill=PANEL, outline=col, width=2)
            c.create_text(x0 + px(10), y + px(20), text=title, anchor='w', fill=col, font=FONT_B)
            c.create_text(x0 + px(56), y + px(12), text=line1, anchor='w', fill=COLORS['fg'], font=SMALL)
            c.create_text(x0 + px(56), y + px(29), text=line2, anchor='w', fill=COLORS['dim'], font=SMALL)
        y += px(46)
        if g['mine'] or n_mine:
            return y
        if n_reg:
            msg = f'등록한 내 장비 {n_reg}칸이 아직 계산에 안 들어갔어요. 지금 숫자는 불러온 빌드의 장비 기준이에요.'
            btn, cmd = f'내 장비 {n_reg}칸 넣기', self._apply_gear
        else:
            msg = '지금 숫자는 불러온 빌드(가이드·샘플)의 장비 기준이에요. 내 장비를 등록하면 내 숫자로 바뀌어요.'
            btn, cmd = '내 장비 등록하러 가기', self._go_register
        c.create_rectangle(px(12), y, w - px(12), y + px(44), fill='#2a2416', outline=COLORS['warn'])
        c.create_text(px(24), y + px(22), text='⚠ ' + msg, anchor='w', fill=COLORS['warn'], font=SMALL,
                      width=w - px(240))
        if getattr(self, 'gap_who_btn', None) is None:
            self.gap_who_btn = ttk.Button(c)
        self.gap_who_btn.configure(text=btn, command=cmd)
        c.create_window(w - px(20), y + px(22), window=self.gap_who_btn, anchor='e')
        return y + px(52)

    def _go_register(self):
        app = self.state.app
        if app is None:
            return
        app.show('아이템 평가')
        page = app.pages.get('아이템 평가')
        if page is not None and hasattr(page, 'registering'):
            page.registering.set(True)
            page._reg_toggled()
        self.state.status('등록 모드를 켰어요. 게임에서 장비 부위마다 마우스를 올리고 F7을 눌러 주세요.')

    def _apply_gear(self):
        app = self.state.app
        page = app.pages.get('아이템 평가') if app else None
        if page is not None:
            page.apply_gear()
            self.view.redraw()

    def _pick_tier(self, t):
        self.gap_tier = t
        self.view.redraw()

    def _gauge(self, c, x, y, width, t, must=True):
        """One compact row: stat icon · bar (current vs need, line at 100%) · numbers. Estimates are drawn
        quietly (blue-grey, no red): they are a comparison, not a condition for the tier."""
        from .. import tier_gap as G
        from . import stat_icons
        name = G.STATS[t.key][0]
        r = px(9)
        stat_icons.draw(c, t.key, x, y, 2 * r)
        c.create_text(x + 2 * r + px(8), y + r, text=name, anchor='w', fill=COLORS['fg'] if must else COLORS['dim'],
                      font=SMALL)
        bx, bw = x + px(130), max(px(120), width - px(330))
        c.create_rectangle(bx, y + r - px(5), bx + bw, y + r + px(5), fill='#232833', outline='')
        ratio = t.ratio
        if ratio is None:                                # not calculated: dashed outline, no fill (unknown, not 0)
            c.create_rectangle(bx, y + r - px(5), bx + bw, y + r + px(5), outline=COLORS['dim'], dash=(3, 3))
        else:
            if must:
                fill = COLORS['good'] if not t.short else (COLORS['bad'] if ratio < 0.8 else COLORS['warn'])
            else:
                fill = '#5f8a74' if not t.short else '#6d7f9c'
            c.create_rectangle(bx, y + r - px(5), bx + bw * min(1.0, ratio) / 1.25, y + r + px(5), fill=fill,
                               outline='')
            mx = bx + bw / 1.25
            c.create_line(mx, y + r - px(8), mx, y + r + px(8), fill=COLORS['fg'], width=2)
        if t.need is None:
            txt = '목표 없음'
        elif t.current is None:
            txt = f'필요 {G.fmt(t.need, t.key)} · 지금 계산 안 됨'
        elif t.short:
            txt = f'{G.fmt(t.current, t.key)} / {G.fmt(t.need, t.key)}  ▼{G.fmt(t.need - t.current, t.key)}'
        else:
            txt = f'{G.fmt(t.current, t.key)} / {G.fmt(t.need, t.key)}  ✓'
        c.create_text(bx + bw + px(8), y + r, text=txt, anchor='w',
                      fill=COLORS['fg'] if (t.short and must) else COLORS['dim'], font=SMALL)
        tag = f'g{t.key}'
        badge = G.STATUS_KR[t.status]
        c.create_text(x + width, y + r, text='ⓘ ' + badge, fill=COLORS['dim'], font=SMALL, anchor='e', tags=tag)
        rows = [(name, 'gold'), (t.source, 'body')]
        from .paperdoll import SHORT
        from ..craft import moddb
        for slot, g, line, room in t.gains:
            rows.append((f'{RING.get(slot) or SHORT.get(slot, slot)}: {moddb.ko_line(line)} 더하면 → '
                         f'+{G.fmt(g, t.key)} ({ROOM_KR[room]})', ROOM_TAG[room]))
        c.tag_bind(tag, '<Enter>', lambda e, rows=rows: self.view.show_tip(e, rows))
        c.tag_bind(tag, '<Motion>', lambda e, rows=rows: self.view.show_tip(e, rows))
        return y + 2 * r

    def _stone(self, c, x, y, t, col):
        """A waystone-like shape with its tier."""
        s = px(34)
        pts = [x, y - s, x + s * 0.8, y - s * 0.4, x + s * 0.8, y + s * 0.5, x, y + s, x - s * 0.8, y + s * 0.5,
               x - s * 0.8, y - s * 0.4]
        c.create_polygon(pts, fill='#2a2f3a', outline=col, width=3)
        c.create_text(x, y - px(4), text=f'{t}' if t else '?', fill=COLORS['fg'], font=(FONT[0], FONT[1] + 8, 'bold'))
        c.create_text(x, y + px(16), text='등급', fill=COLORS['dim'], font=SMALL)

    def _draw_check(self, c, w, y):
        r = self.res
        _wrap(c, px(12), y, '이 경로석으로 들어가도 될까?', w, FONT_B, COLORS['gold'], 'nw', 'left')
        y += px(28)
        if not r:
            c.create_rectangle(px(12), y, w - px(12), y + px(90), fill=PANEL, outline=COLORS['line'])
            _wrap(c, w / 2, y + px(24), '게임에서 경로석에 마우스를 올리고 F7을 누르면 여기에 신호등이 떠요.\n'
                  '(앱에서는 경로석을 Ctrl+C 한 뒤 "붙여넣기")', w - px(60), FONT, COLORS['dim'])
            return y + px(90)
        top = y
        # traffic light
        lx, ly = px(60), y + px(70)
        c.create_rectangle(lx - px(26), ly - px(66), lx + px(26), ly + px(66), fill='#0d1016', outline='#3a4252', width=2)
        for i, k in enumerate(('stop', 'care', 'go')):
            on = r['verdict'] == k
            cy = ly - px(42) + i * px(42)
            c.create_oval(lx - px(17), cy - px(17), lx + px(17), cy + px(17), fill=LIGHT[k] if on else '#232833',
                          outline='')
        if r['verdict'] == 'check':                     # nothing lit: not known to be safe
            c.create_text(lx, ly, text='?', fill=COLORS['fg'], font=(FONT[0], FONT[1] + 8, 'bold'))
        # stone + verdict
        self._stone(c, px(150), y + px(56), r['tier'], LIGHT[r['verdict']])
        x0 = px(205)
        _wrap(c, x0, y + px(6), W.VERDICT_KR[r['verdict']], w - x0 - px(12), (FONT[0], FONT[1] + 6, 'bold'),
              LIGHT[r['verdict']], 'nw', 'left')
        sub = [f'위험 줄 {r["mods"]}개 감지 (속성 수 아님)']
        if r.get('revives') is not None:
            sub.append(f'부활 {r["revives"]}번')
        if r.get('quantity') is not None:
            sub.append(f'아이템 수량 +{r["quantity"]}%')
        if r.get('corrupted'):
            sub.append('타락')
        _wrap(c, x0, y + px(40), ' · '.join(sub), w - x0, SMALL, COLORS['dim'], 'nw', 'left')
        # score bars: survival (stop at 5) and clear (warn at 4)
        lg = W.data().get('logic', {})
        by = y + px(66)
        for label, val, cap, col in (('생존 위험', r['survival'], lg.get('survival_stop', 5), COLORS['bad']),
                                     ('클리어 방해', r['clear'], lg.get('clear_warn', 4), '#f09a4a')):
            c.create_text(x0, by, text=label, anchor='w', fill=COLORS['fg'], font=SMALL)
            bx, bw = x0 + px(80), px(180)
            c.create_rectangle(bx, by - px(6), bx + bw, by + px(6), fill='#232833', outline='')
            full = min(1.0, val / max(1, cap + 2))
            c.create_rectangle(bx, by - px(6), bx + bw * full, by + px(6), fill=col, outline='')
            mx = bx + bw * cap / (cap + 2)
            c.create_line(mx, by - px(9), mx, by + px(9), fill=COLORS['fg'], width=2)
            c.create_text(bx + bw + px(8), by, text=f'{val}점 (선 {cap})', anchor='w', fill=COLORS['dim'], font=SMALL)
            by += px(24)
        y = max(ly + px(70), by) + px(6)
        # danger chips, hover = the line and why
        x = px(12)
        if not r['hits']:
            _chip(c, x, y + px(10), '✓ 알아본 옵션엔 위험 없음', COLORS['good'])
            y += px(26)
        for h in sorted(r['hits'], key=lambda h: (h['cat'] != 'survival', -h['sev'])):
            col = SEV_COL.get(h['sev'], COLORS['warn']) if h['cat'] == 'survival' else COLORS['blue']
            mark = '☠' if h['cat'] == 'survival' else '⏳'
            label = f'{mark} {h["short"]} {"●" * h["sev"]}' + (f' ▲{h.get("who", "내 빌드")}' if h.get('worse') else '')
            tw = len(label) * px(9) + px(24)
            if x + tw > w - px(12):
                x, y = px(12), y + px(30)
            tag = f'h{id(h)}'
            right = _chip(c, x, y + px(10), label, col)
            c.addtag_overlapping(tag, x, y, right, y + px(20))
            rows = [(h['short'], 'gold'), (h['line'], 'body'),
                    (('죽을 위험' if h['cat'] == 'survival' else '클리어가 느려짐') + f' · 위험도 {h["sev"]}', 'dim')]
            if h.get('mine'):
                rows.append((h.get('who', '내 빌드') + ': ' + h['mine'], 'warn' if h.get('worse') else 'good'))
            if h.get('note'):
                rows.append((h['note'], 'dim'))
            c.tag_bind(tag, '<Enter>', lambda e, rows=rows: self.view.show_tip(e, rows))
            c.tag_bind(tag, '<Motion>', lambda e, rows=rows: self.view.show_tip(e, rows))
            x = right + px(8)
        y += px(34)
        for h in [h for h in r['hits'] if h.get('worse')]:      # why it is deadly for MY build, one line each
            _wrap(c, px(12), y, f'▲ {h["short"]}: {h["mine"]}' + ('' if h.get('who', '내 빌드') == '내 빌드'
                                                                  else ' (참고 빌드 숫자)'), w - px(24), SMALL,
                  COLORS['bad'] if h['cat'] == 'survival' else COLORS['warn'], 'nw', 'left')
            y += px(20)
        if any(h.get('worse') for h in r['hits']):
            y += px(12)                                      # the chip below is drawn around its centre
        if r['clear_warn']:
            _chip(c, px(12), y, '⏳ 클리어가 느려서 수익용으로는 비추', COLORS['blue'])
            y += px(28)
        for n in r['notes']:
            _wrap(c, px(12), y, '• ' + n, w - px(24), SMALL, COLORS['warn'], 'nw', 'left')
            y += px(20)
        b = W.band(r['tier'])
        if b and b.get('waystone'):
            _wrap(c, px(12), y + px(2), f'{b["kr"]} 경로석: {b["waystone"]}', w - px(24), SMALL, COLORS['dim'], 'nw', 'left')
            y += px(22)
        if r.get('unknown'):
            _wrap(c, px(12), y + px(2), '모르는 줄: ' + ' / '.join(r['unknown']), w - px(24), SMALL, COLORS['dim'], 'nw',
                  'left')
            y += px(22)
        tail = ('' if r.get('mine') else
                ('지금 빌드는 참고 빌드라 내 숫자가 아니에요: 내 빌드 탭에서 "내 캐릭터"로 표시하면 내 숫자로 봐요.'
                 if r.get('ref_stats') else '내 빌드 숫자는 아직 안 봐요: 내 빌드 탭에서 계산하면 반영돼요.'))
        _wrap(c, px(12), y + px(2), W.basis(r) + '. 점수 기준선과 6속성 부활 0번은 연구 정리값이에요 (게임 숫자 확인 전). '
              + tail, w - px(24), SMALL, COLORS['dim'], 'nw', 'left')
        return y + px(22)

    def _draw_ladder(self, c, w, y):
        sp = self.stable()
        _wrap(c, px(12), y, '이 캐릭터(빌드) 맵 기록으로 본 티어', w, FONT_B, COLORS['gold'], 'nw', 'left')
        y += px(28)
        head = []
        if sp['stable']:
            head.append(f'★ 안정 {sp["stable"]}T' + (' (임시)' if sp['provisional'] else ''))
            if sp['push']:
                head.append(f'▲ 도전 {sp["push"]}T (강한 지도 보스 지도에서만)')
            elif sp.get('top'):
                head.append('16티어는 한 단계 올리기가 아니라 15티어 경로석 타락으로만 (따로)')
        else:
            head.append('아직 기준을 넘은 티어가 없어요: 시세 탭 "맵 기록"으로 판을 기록하면 채워져요')
        _wrap(c, px(12), y, '   '.join(head), w - px(24), FONT, COLORS['fg'], 'nw', 'left')
        y += px(30)
        table = sp['table']
        n = 16
        gap = px(4)
        cw = max(px(30), (w - px(24) - gap * (n - 1)) / n)
        hmax = px(110)
        base = y + hmax
        need = sp['need']
        for t in range(1, n + 1):
            x = px(12) + (t - 1) * (cw + gap)
            row = table.get(t)
            if row:
                col = COLORS['good'] if row['ok'] else COLORS['bad']
                h = max(px(8), hmax * min(1.0, row['runs'] / need))
            else:
                col, h = '#2a303c', px(6)
            c.create_rectangle(x, base - hmax, x + cw, base, fill='#161b24', outline='')
            item = c.create_rectangle(x, base - h, x + cw, base, fill=col, outline='')
            c.create_text(x + cw / 2, base + px(12), text=f'{t}', fill=COLORS['fg'], font=SMALL)
            if t == sp['stable']:
                c.create_text(x + cw / 2, base - hmax - px(12), text='★', fill=COLORS['gold'], font=FONT_B)
            if t == sp['push']:
                c.create_text(x + cw / 2, base - hmax - px(12), text='▲', fill=COLORS['blue'], font=FONT_B)
            if row:
                rows = [(f'{t}티어 · 최근 {row["runs"]}판', 'gold'),
                        (f'사망 {row["deaths"]} · 실패 {row["failed"]} · 경로석 회수 {row["back"]} (판당 {row["return"]:.1f})',
                         'body'),
                        ('기준 통과' if row['ok'] else '기준 미달 (사망 1 이하, 실패 0, 회수 판당 1 이상)',
                         'good' if row['ok'] else 'warn')]
                if not row['enough']:
                    rows.append((f'{need}판이 모이면 확정 (지금 {row["runs"]}판)', 'dim'))
                c.tag_bind(item, '<Enter>', lambda e, rows=rows: self.view.show_tip(e, rows))
                c.tag_bind(item, '<Motion>', lambda e, rows=rows: self.view.show_tip(e, rows))
        y = base + px(30)
        note = ('막대 높이 = 그 티어 기록 판 수 (10판이면 꽉 참) · 초록 = 안정 기준 통과, 빨강 = 미달. '
                '기준: 최근 10판 사망 1 이하, 실패 0, 경로석 회수 판당 1 이상 (연구 정리값). '
                '시세 탭 "맵 끝"에서 실패·회수를 적은 판만 세요.')
        if not self.profile():
            note += ' 빌드 탭에서 이 캐릭터 빌드를 불러와야 기록이 캐릭터별로 세져요.'
        if sp.get('not_counted'):
            note += (f' 안 센 판 {sp["not_counted"]}개: 다른 캐릭터, 예전(1.8.2 전) 기록, 결과를 안 적은 판, '
                     '저절로 닫힌 판.')
        _wrap(c, px(12), y, note, w - px(24), SMALL, COLORS['dim'], 'nw', 'left')
        return y + px(36)


def card_rows(res: dict, sp: dict | None = None) -> list:
    """Rows for the in-game card (F7 on a waystone)."""
    v = res['verdict']
    dots = '●'
    rows = [(f'경로석 {res["tier"] or "?"}등급 · 위험 줄 {res["mods"]}개', 'title'),
            (f'{dots} {W.VERDICT_KR[v]}', W.VERDICT_STYLE[v]), (W.basis(res), 'dim'), ('sep', 'sep')]
    surv = [h for h in res['hits'] if h['cat'] == 'survival']
    clear = [h for h in res['hits'] if h['cat'] == 'clear']
    if surv:
        rows.append(('☠ ' + ' · '.join(f'{h["short"]}{"●" * h["sev"]}' for h in sorted(surv, key=lambda h: -h['sev'])),
                     'bad' if res['survival'] >= 5 else 'warn'))
    for h in [h for h in res['hits'] if h.get('worse')][:3]:     # deadly for MY build: said on the game card
        rows.append((f'▲ {h["short"]}: {h["mine"]}' + ('' if h.get('who', '내 빌드') == '내 빌드' else ' (참고 빌드)'), 'bad' if h['cat'] == 'survival' else 'warn'))
    if clear:
        rows.append(('⏳ ' + ' · '.join(h['short'] for h in clear) + (' → 수익용 비추' if res['clear_warn'] else ''), 'dim'))
    if not res['hits'] and not res.get('unknown') and res['lines']:
        rows.append(('알아본 옵션 중 위험한 것 없음', 'good'))
    for n in res['notes']:
        rows.append((n, 'warn'))
    if sp and sp.get('stable'):
        rows.append((f'내 기록: ★ 안정 {sp["stable"]}T{" (임시)" if sp["provisional"] else ""} · ▲ 도전 {sp["push"]}T', 'gold'))
    return rows
