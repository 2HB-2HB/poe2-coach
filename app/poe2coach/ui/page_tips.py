"""팁 탭: 그림으로 보는 막별 퀘스트 지도(꼭 챙길 영구 보상), 전직 포인트 흐름, 목걸이 주입(액체 감정 3개 → 패시브),
각종 팁 카드. 긴 설명은 마우스를 올리면 나와요 (user 2026-12-22: "텍스트보다 이미지 도식화").

자료는 앱에 들어 있는 data/tips.json, data/instill.json (2026-12-22 기준). 인터넷은 "시세 다시 계산"을 누를 때만
poe.ninja에 써요. 게임 화면·클립보드는 읽지 않아요."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import tips as T
from .common import COLORS, FONT, FONT_B, FONT_BIG, px, button, run_bg, place_tip, pointer_left

BG = COLORS['bg']
PANEL = COLORS['panel']
LINE = COLORS['line']
SMALL = (FONT[0], FONT[1] - 1)
ROAD = '#4a3f22'
CAT_COL = {'스토리': '#e8b64c', '영구 보상': '#6fd08c', '전직': '#c8a2ff', '선택': '#8a93a6', '추천 들르기': '#6fd08c'}


def _icons(widget):
    root = widget.winfo_toplevel()
    ic = getattr(root, '_game_icons', None)
    if ic is None:
        from .game_icons import Icons
        ic = root._game_icons = Icons(root)
    return ic


class _Scroll(tk.Frame):
    """A canvas that scrolls up and down and redraws itself when its width changes."""

    def __init__(self, parent, draw):
        super().__init__(parent, bg=BG)
        self.draw = draw
        self.c = tk.Canvas(self, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient='vertical', command=self.c.yview)
        self.c.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.c.pack(side='left', fill='both', expand=True)
        self._lastw = 0
        self.c.bind('<Configure>', self._resized)
        for ev in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.c.bind(ev, self._wheel)
        self.tip = tk.Frame(self.c, bg='#0f141d', highlightthickness=1, highlightbackground=COLORS['gold'],
                            padx=10, pady=8)
        self.c.bind('<Leave>', lambda _e: self.after(60, self._leave))
        # the card goes away as soon as the pointer is off every item that has one (not only when it leaves the canvas)
        self.c.bind('<Motion>', self._moved, add='+')

    def _resized(self, e):
        if abs(e.width - self._lastw) > 4:
            self._lastw = e.width
            self.redraw()

    def redraw(self):
        self.c.delete('all')
        self.c._keep = []
        self.hide_tip()
        h = self.draw(self.c, max(self.c.winfo_width(), px(600)))
        self.c.configure(scrollregion=(0, 0, self.c.winfo_width(), max(h, self.c.winfo_height())))

    def _wheel(self, e):
        bb = self.c.bbox('all')
        if not bb or bb[3] <= self.c.winfo_height():
            return
        self.c.yview_scroll(-3 if (getattr(e, 'delta', 0) > 0 or getattr(e, 'num', 0) == 4) else 3, 'units')

    # hover card
    def show_tip(self, e, rows):
        if getattr(self.tip, '_rows', None) != rows:
            for w in self.tip.winfo_children():
                w.destroy()
            for text, style in rows:
                if not text:
                    continue
                fg = {'gold': COLORS['gold'], 'good': COLORS['good'], 'dim': COLORS['dim'], 'warn': COLORS['warn'],
                      'blue': COLORS['blue']}.get(style, COLORS['fg'])
                font = FONT_B if style in ('gold', 'bold') else FONT
                tk.Label(self.tip, text=text, bg='#0f141d', fg=fg, font=font, justify='left', anchor='w',
                         wraplength=px(380)).pack(anchor='w', fill='x')
            self.tip._rows = rows
            self.tip._at = None
        place_tip(self.tip, self.c, e.x, e.y)

    def _moved(self, e):
        if self.tip.winfo_ismapped():
            self.after_idle(lambda x=e.x, y=e.y: self._still_on_item(x, y))

    def _still_on_item(self, x, y):
        if not self.tip.winfo_ismapped():
            return
        c = self.c
        cx, cy = c.canvasx(x), c.canvasy(y)
        for i in c.find_overlapping(cx - 1, cy - 1, cx + 1, cy + 1):
            for t in (i,) + tuple(c.gettags(i)):
                if any(seq in ('<Enter>', '<Motion>') for seq in c.tag_bind(t)):
                    return
        self.hide_tip()

    def hide_tip(self):
        self.tip.place_forget()
        self.tip._at = None
        self.tip._rows = None

    def _leave(self):
        if pointer_left(self.c, self.tip):
            self.hide_tip()


def _wrap(c, x, y, text, width, font=FONT, fill=None, anchor='n', justify='center'):
    return c.create_text(x, y, text=text, width=width, font=font, fill=fill or COLORS['fg'], anchor=anchor,
                         justify=justify)


def _bottom(c, item):
    bb = c.bbox(item)
    return bb[3] if bb else 0


def _chip(c, x, y, text, col, font=SMALL):
    """A small framed label; returns its right edge."""
    t = c.create_text(x + px(8), y, anchor='w', text=text, fill=col, font=font)
    bb = c.bbox(t)
    r = c.create_rectangle(x, bb[1] - px(3), bb[2] + px(8), bb[3] + px(3), fill=PANEL, outline=col)
    c.tag_raise(t, r)
    return bb[2] + px(8)


class TipsPage(ttk.Frame):
    title = '팁'
    icon = 'tips'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.live = None              # {english emotion name: divine, '_ex_per_div': n} after "시세 다시 계산"
        self.live_from = None         # (league, HH:MM) of those prices
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill='both', expand=True)
        self.acts = _Scroll(self.nb, self._draw_acts)
        self.nb.add(self.acts, text='막별 퀘스트 지도')
        self.asc = _Scroll(self.nb, self._draw_ascend)
        self.nb.add(self.asc, text='전직 포인트 · 엔드게임 보상')
        self._build_instill()
        self._build_tips()
        state.on_build(lambda *_a: (self.ins.redraw(), self.acts.redraw()))

    # ------------------------------------------------------------------ 막별 퀘스트 지도
    @staticmethod
    def _done_key(r):
        return f'{r.get("area")}|{r.get("reward_kr")}'

    @staticmethod
    def _profile():
        """Whose ticks these are: the saved build profile in use (one per character), never shared between them."""
        try:
            from .. import builds_store
            cur = builds_store.current()
        except Exception:
            cur = None
        return (cur['id'], cur.get('name') or '빌드') if cur else ('_none', '빌드 없음')

    def _done(self) -> set:
        by = getattr(self.state.settings, 'tips_done_by', None) or {}
        return set(by.get(self._profile()[0], []))

    def _take_old(self):
        """Move the old shared ticks to the build in use (only when asked; never copied to every character)."""
        st = self.state.settings
        by = dict(getattr(st, 'tips_done_by', None) or {})
        key = self._profile()[0]
        by[key] = sorted(set(by.get(key, [])) | set(st.tips_done or []))
        st.tips_done_by, st.tips_done = by, []
        try:
            st.save()
        except Exception:
            pass
        self.acts.redraw()

    def _toggle_done(self, r):
        by = dict(getattr(self.state.settings, 'tips_done_by', None) or {})
        key = self._profile()[0]
        done = list(by.get(key, []))
        k = self._done_key(r)
        if k in done:
            done.remove(k)
        else:
            done.append(k)
        by[key] = done
        self.state.settings.tips_done_by = by
        try:
            self.state.settings.save()
        except Exception:
            pass
        top = self.acts.c.yview()[0]
        self.acts.redraw()
        self.acts.c.yview_moveto(top)

    def _reward_icon(self, c, x, y, r, done, tag, rad=None):
        """A round badge for one reward: game picture when the reward is an item, a coloured stat badge otherwise."""
        lk = T.reward_look(r)
        rad = rad or px(25)
        col = lk['color'] if not done else '#5c6880'
        c.create_oval(x - rad - 4, y - rad - 4, x + rad + 4, y + rad + 4, fill=BG, outline='', tags=tag)
        cols = lk.get('colors') or []
        c.create_oval(x - rad, y - rad, x + rad, y + rad, outline=col, width=3, fill=PANEL, tags=tag)
        if len(cols) > 1 and not done:                     # pick-one between elements: the ring in their colours
            step = 360 / len(cols)
            for i, cc in enumerate(cols):
                c.create_arc(x - rad, y - rad, x + rad, y + rad, start=90 + i * step, extent=step, style='arc',
                             outline=cc, width=4, tags=tag)
        img = _icons(self).tip(lk['item'], int(rad * 1.6), dim=done) if lk['item'] else None
        if img is not None:
            c.create_image(x, y, image=img, tags=tag)
        else:
            c.create_text(x, y, text=lk['glyph'] or '★', fill=col, font=FONT_B, tags=tag)
        if lk['choice'] and rad >= px(20):          # small badges: the label beside says "하나 선택"
            c.create_rectangle(x + rad - px(12), y - rad - px(8), x + rad + px(18), y - rad + px(10),
                               fill='#3a3220', outline=COLORS['gold'], tags=tag)
            c.create_text(x + rad + px(3), y - rad + px(1), text='택1', fill=COLORS['gold'], font=SMALL, tags=tag)
        if done:
            c.create_oval(x + rad - px(12), y + rad - px(12), x + rad + px(8), y + rad + px(8), fill=COLORS['good'],
                          outline='', tags=tag)
            c.create_text(x + rad - px(2), y + rad - px(2), text='✓', fill='#0f141d', font=FONT_B, tags=tag)
        return lk

    def _draw_acts(self, c, W):
        cr = T.tips().get('campaign_rewards', {})
        done = self._done()
        y = px(10)
        who = self._profile()[1]
        t = c.create_text(px(14), y, anchor='nw', fill=COLORS['gold'], font=SMALL, width=W - px(30),
                          text=f'✓ 표시는 지금 빌드({who})에만 저장돼요. 다른 캐릭터 빌드로 바꾸면 그 캐릭터 것이 따로 보여요.')
        y = _bottom(c, t) + px(6)
        old = list(getattr(self.state.settings, 'tips_done', []) or [])
        if old:
            right = _chip(c, px(14), y + px(10), f'⤵ 예전 ✓ {len(old)}개를 이 빌드로 가져오기', COLORS['blue'])
            c.addtag_overlapping('takeold', px(14), y, right, y + px(20))
            c.tag_bind('takeold', '<Button-1>', lambda _e: self._take_old())
            y += px(28)
        t = c.create_text(px(14), y, anchor='nw', fill=COLORS['dim'], font=SMALL, width=W - px(30),
                          text='막마다 메인 퀘스트 순서대로 번호를 붙였어요 (위→아래, 왼→오른). 파란 상자 = 순서 자유, 점선 칸 = 곁길 '
                               '(초록 점선 = 보상 때문에 들를 곳), 점선 화살표 = 마을·순간이동으로 가는 곳. 동그라미가 영구 보상이에요: '
                               '마우스를 올리면 할 일, 누르면 "챙김" ✓ (다시 누르면 취소). 리그·탐험 지역은 뺐어요.')
        y = _bottom(c, t) + px(10)
        y = self._route_legend(c, W, y) + px(8)
        y = self._now_card(c, W, y, cr, done)
        tot = cr.get('totals') or {}
        if tot:
            res = tot.get('res') or {}
            chips = [('패시브', f'+{tot.get("weapon_set_passive", "?")}', '#e8b64c'),
                     ('정신력', f'+{tot.get("spirit", "?")}', '#9d7bff'),
                     ('화염 저항', f'+{res.get("fire", "?")}%', '#e0603a'), ('냉기 저항', f'+{res.get("cold", "?")}%', '#58b4e8'),
                     ('번개 저항', f'+{res.get("lightning", "?")}%', '#f2cf3a'),
                     ('생명력', f'+{tot.get("life_flat", "?")}, {tot.get("life_pct", "?")}%', '#e05555'),
                     ('호신부 슬롯', f'+{tot.get("charm_slots", "?")}', '#7fd1a8')]
            c.create_text(px(14), y + px(12), anchor='w', text='캠페인 전체 합계', fill=COLORS['gold'], font=FONT_BIG)
            x = px(170)
            for name, val, col in chips:
                if x + px(130) > W:
                    x, y = px(170), y + px(32)
                x = _chip(c, x, y + px(12), f'{name} {val}', col, FONT_B) + px(6)
            y += px(44)
        for act in cr.get('acts', []):
            y = self._draw_act(c, W, y, act, done) + px(22)
        return y

    def _draw_act(self, c, W, y, act, done):
        c.create_rectangle(px(8), y, W - px(8), y + px(40), fill='#202a3b', outline='')
        c.create_rectangle(px(8), y, px(14), y + px(40), fill=COLORS['gold'], outline='')
        c.create_text(px(26), y + px(20), anchor='w', text=act.get('title') or f'{act.get("act")}장',
                      fill=COLORS['gold'], font=FONT_BIG)
        x = px(90)
        for name, val, col in T.act_totals(act):
            x = _chip(c, x, y + px(20), f'{name} {val}', col) + px(6)
        cum = T.act_cumulative(act.get('act'))
        if cum:
            c.create_text(W - px(120), y + px(20), anchor='e', fill='#c3ccd9', font=SMALL,
                          text=f'여기까지 누적: 패시브 +{cum["passive"]} · 정신력 {cum["spirit"]}')
        rs_all = act.get('rewards', [])
        got = sum(1 for r in rs_all if self._done_key(r) in done)
        c.create_text(W - px(20), y + px(20), anchor='e', text=f'챙김 {got}/{len(rs_all)}',
                      fill=COLORS['good'] if rs_all and got == len(rs_all) else COLORS['dim'], font=FONT_B)
        y += px(52)
        route = T.route_of(act.get('act'))
        if route:
            return self._draw_route(c, W, y, act, route, done)
        path = T.act_path(act)
        cols = max(3, int((W - px(40)) // px(140)))
        dx = (W - px(40)) / cols
        row_h = px(150)
        pts = []
        for i, (area, name, rs) in enumerate(path):
            row, col = divmod(i, cols)
            if row % 2:                                    # winding road: every other row runs right to left
                col = cols - 1 - col
            pts.append((px(20) + dx * (col + 0.5), y + px(30) + row * row_h, area, name, rs))
        for (x0, y0, *_a), (x1, y1, *_b) in zip(pts, pts[1:]):
            if y0 == y1:
                c.create_line(x0, y0, x1, y1, fill=ROAD, width=px(6), capstyle='round')
            else:                                          # row change: the road turns down at the edge
                c.create_line(x0, y0, x0, y1, fill=ROAD, width=px(6), capstyle='round', smooth=True)
        if pts:                                            # start flag
            x0, y0 = pts[0][0], pts[0][1]
            c.create_text(x0 - dx / 2 + px(6), y0 - px(26), anchor='w', text='시작', fill=COLORS['dim'], font=SMALL)
        bottom = y
        for x, yy, area, name, rs in pts:
            if not rs:
                c.create_oval(x - px(7), yy - px(7), x + px(7), yy + px(7), fill='#3b4558', outline='#5c6880', width=2)
                bottom = max(bottom, _bottom(c, _wrap(c, x, yy + px(12), name, dx - px(12), SMALL, '#8a93a6')))
                continue
            shown = rs[:2]                                 # two rewards in one zone sit side by side
            for j, r in enumerate(shown):
                ox = (j - (len(shown) - 1) / 2) * px(60)
                tag = f'rw_{area}_{j}'
                lk = self._reward_icon(c, x + ox, yy, r, self._done_key(r) in done, tag)
                c.tag_bind(tag, '<Motion>', lambda e, r=r: self._act_tip(e, r))
                c.tag_bind(tag, '<Enter>', lambda e, r=r: (c.configure(cursor='hand2'), self._act_tip(e, r)))
                c.tag_bind(tag, '<Leave>', lambda _e: (c.configure(cursor=''), self.acts.after(60, self.acts._leave)))
                c.tag_bind(tag, '<Button-1>', lambda _e, r=r: self._toggle_done(r))
            all_done = all(self._done_key(r) in done for r in rs)
            t = _wrap(c, x, yy + px(34), name, dx - px(8), FONT_B, '#8a93a6' if all_done else COLORS['fg'])
            yb = _bottom(c, t)
            for r in rs:
                lk = T.reward_look(r)
                t = _wrap(c, x, yb + px(1), lk['short'], dx - px(8), SMALL, '#8a93a6' if all_done else lk['color'])
                yb = _bottom(c, t)
            bottom = max(bottom, yb)
        return bottom

    # ---- main-quest order (data/campaign_route.json): numbered cards in story order, any-order boxes, side trips
    def _draw_route(self, c, W, y, act, route, done):
        x0, x1 = px(16), W - px(16)
        gap = px(30)
        cols = max(2, int((x1 - x0 + gap) // (px(210) + gap)))
        cw = (x1 - x0 - gap * (cols - 1)) / cols
        seq = []                                   # flatten: plain steps go in rows, groups make their own box
        for st in route:
            if st.get('lanes'):
                if seq:
                    y = self._route_rows(c, x0, y, cw, gap, cols, seq, act, done) + px(16)
                    seq = []
                y = self._route_group(c, x0, x1, y, cw, gap, st, act, done) + px(16)
            else:
                seq.append(st)
        if seq:
            y = self._route_rows(c, x0, y, cw, gap, cols, seq, act, done, arrow_out=False)
        return y

    def _route_rows(self, c, x0, y, cw, gap, cols, steps, act, done, arrow_out=True):
        """Cards left to right, wrapping into rows; an arrow between cards (dashed + 마을 when from_town)."""
        for i in range(0, len(steps), cols):
            row = steps[i:i + cols]
            bottom = y
            spots = []
            for j, st in enumerate(row):
                x = x0 + j * (cw + gap)
                b, mid = self._route_card(c, x, y, cw, st, act, done)
                spots.append((x, mid, st))
                bottom = max(bottom, b)
            for (xa, ma, _a), (xb, mb, sb) in zip(spots, spots[1:]):
                self._route_arrow(c, xa + cw + px(4), xb - px(4), y + px(18), sb.get('from_town'))
            last = i + cols >= len(steps)
            if not last or arrow_out:                  # the road goes on (next row / next box)
                xe = spots[-1][0] + cw
                nxt = steps[i + cols] if not last else None
                self._route_arrow(c, xe + px(4), xe + gap - px(2), y + px(18), (nxt or {}).get('from_town'))
            y = bottom + px(14)
        return y - px(14)

    def _route_arrow(self, c, xa, xb, y, from_town):
        if xb - xa < px(8):
            return
        c.create_line(xa, y, xb, y, fill=COLORS['gold'], width=2, arrow='last', arrowshape=(8, 9, 4),
                      dash=(4, 3) if from_town else None)
        if from_town:
            c.create_text((xa + xb) / 2, y - px(9), text='마을', fill=COLORS['dim'], font=(FONT[0], FONT[1] - 2))

    def _route_card(self, c, x, y, w, st, act, done, side=False):
        """One zone card. Returns (bottom incl. side trips, y of the title line)."""
        pad = px(9)
        town = st.get('town')
        col = '#7d8799' if town else (('#6fd08c' if st.get('recommended') else '#7d8799') if side else COLORS['gold'])
        items = []
        tx = x + pad
        here = bool(st.get('area')) and st.get('area') == getattr(self.state, 'zone', None)
        if here:
            col = COLORS['good']
        if not side and st.get('step') and not st.get('_no_num'):
            badge = '#5d6a80' if town else COLORS['gold']
            n = str(st['step'])
            bw = px(12) + px(7) * len(n)
            items.append(c.create_rectangle(tx, y + pad, tx + bw, y + pad + px(19), fill=badge, outline=''))
            items.append(c.create_text(tx + bw / 2, y + pad + px(10), text=n, fill='#141923', font=FONT_B))
            tx += bw + px(6)
        title = st.get('zone_kr') or st.get('zone_en') or st.get('area', '')
        t = c.create_text(tx, y + pad + px(10), anchor='w', text=title, fill=COLORS['fg'], font=FONT_B,
                          width=x + w - pad - tx)
        items.append(t)
        yy = _bottom(c, t) + px(3)
        cat = T.step_category(st, act, side)          # [스토리] [영구 보상] [전직] [선택]
        cx = x + pad
        if here:                                  # an area on the route twice: the log can't tell which visit
            pos = T.where_on_route(st['area'])
            here_txt = '지금 여기?' if pos and len(pos['visits']) > 1 else '지금 여기'
        for name in ([(here_txt, COLORS['good'])] if here else []) + [(n, CAT_COL[n]) for n in cat]:
            cx = _chip(c, cx, yy + px(8), name[0], name[1], (FONT[0], FONT[1] - 2)) + px(4)
        if here or cat:
            yy += px(18)
        if st.get('must_kill_kr'):
            t = c.create_text(x + pad, yy, anchor='nw', text='☠ ' + st['must_kill_kr'], fill='#ef7b7b', font=SMALL,
                              width=w - 2 * pad)
            yy = _bottom(c, t) + px(2)
        do = st.get('do_kr') or ''
        if do:
            t = c.create_text(x + pad, yy, anchor='nw', text=do, fill=COLORS['dim'] if not side else '#c3ccd9',
                              font=SMALL, width=w - 2 * pad)
            yy = _bottom(c, t) + px(2)
        if side and st.get('why_kr'):
            t = c.create_text(x + pad, yy, anchor='nw', text=st['why_kr'], fill='#8a93a6', font=SMALL,
                              width=w - 2 * pad)
            yy = _bottom(c, t) + px(2)
        rs = T.rewards_of(act, st.get('reward_refs'))
        for k, r in enumerate(rs):
            rad = px(15)
            cx, cy = x + pad + rad, yy + rad + px(4)
            tag = f'rt_{act.get("act")}_{st.get("step") or st.get("area")}_{side}_{k}'
            got = self._done_key(r) in done
            lk = self._reward_icon(c, cx, cy, r, got, tag, rad=rad)
            t = c.create_text(cx + rad + px(8), cy, anchor='w', text=lk['short'],
                              fill='#8a93a6' if got else lk['color'], font=FONT_B, width=w - 2 * pad - 2 * rad - px(8),
                              tags=tag)
            c.tag_bind(tag, '<Motion>', lambda e, r=r: self._act_tip(e, r))
            c.tag_bind(tag, '<Enter>', lambda e, r=r: (c.configure(cursor='hand2'), self._act_tip(e, r)))
            c.tag_bind(tag, '<Leave>', lambda _e: (c.configure(cursor=''), self.acts.after(60, self.acts._leave)))
            c.tag_bind(tag, '<Button-1>', lambda _e, r=r: self._toggle_done(r))
            yy = max(cy + rad, _bottom(c, t)) + px(4)
        if side and st.get('then_kr'):
            t = c.create_text(x + pad, yy, anchor='nw', text='→ ' + ' → '.join(st['then_kr']), fill='#8a93a6',
                              font=SMALL, width=w - 2 * pad)
            yy = _bottom(c, t) + px(2)
        bottom = yy + pad - px(2)
        rect = c.create_rectangle(x, y, x + w, bottom, fill=PANEL, outline=col, width=2,
                                  dash=(5, 3) if side else None)
        c.tag_lower(rect)
        mid = y + pad + px(10)
        for sd in st.get('sides') or []:               # side trips hang under their zone, dashed
            if self._hide_optional() and not sd.get('recommended') and not sd.get('reward_refs'):
                continue
            c.create_line(x + px(18), bottom, x + px(18), bottom + px(10), fill='#7d8799', dash=(3, 2))
            sb, _m = self._route_card(c, x, bottom + px(10), w, sd, act, done, side=True)
            bottom = sb
        c.tag_lower('bgbox')
        return bottom, mid

    def _hide_optional(self):
        return bool(getattr(self.state.settings, 'tips_hide_optional', False))

    def _toggle_optional(self):
        st = self.state.settings
        st.tips_hide_optional = not self._hide_optional()
        try:
            st.save()
        except Exception:
            pass
        top = self.acts.c.yview()[0]
        self.acts.redraw()
        self.acts.c.yview_moveto(top)

    def zone_changed(self):
        """Client.txt said the character entered another area: move the "지금 여기" mark (no screen read)."""
        if getattr(self, '_zone_drawn', None) == getattr(self.state, 'zone', None):
            return
        try:
            top = self.acts.c.yview()[0]
            self.acts.redraw()
            self.acts.c.yview_moveto(top)
        except Exception:
            pass

    def _route_legend(self, c, W, y):
        x = px(14)
        for name, key in (('스토리 = 금색 칸', '스토리'), ('영구 보상', '영구 보상'), ('전직', '전직'),
                          ('선택 = 점선 칸', '선택')):
            x = _chip(c, x, y + px(10), name, CAT_COL[key]) + px(6)
        label = '☑ 선택 숨김' if self._hide_optional() else '☐ 선택 숨기기 (부캐 빨리 밀 때)'
        r = _chip(c, x + px(16), y + px(10), label, COLORS['blue'], FONT_B)
        c.create_rectangle(x + px(16), y - px(2), r, y + px(22), outline='', fill='', tags=('opt_toggle',))
        c.addtag_overlapping('opt_toggle', x + px(16), y, r, y + px(20))
        c.tag_bind('opt_toggle', '<Button-1>', lambda _e: self._toggle_optional())
        c.tag_bind('opt_toggle', '<Enter>', lambda _e: c.configure(cursor='hand2'))
        c.tag_bind('opt_toggle', '<Leave>', lambda _e: c.configure(cursor=''))
        return y + px(22)

    def _now_card(self, c, W, y, cr, done):
        """Top card from the game log's current area: where I am, the next zone, and rewards here I'd have to come
        back for if I leave now (user doc 2026-12-24). Nothing when the area isn't on the campaign route."""
        zone = getattr(self.state, 'zone', None)
        self._zone_drawn = zone
        pos = T.where_on_route(zone) if zone else None
        if not pos:
            return y
        act_no, visits = pos['act'], pos['visits']
        act = next((a for a in cr.get('acts', []) if a.get('act') == act_no), {})
        miss, seen = [], set()
        for v in visits:
            st = v['step']
            for refs in [st.get('reward_refs')] + [sd.get('reward_refs') for sd in st.get('sides') or []]:
                for r in T.rewards_of(act, refs):
                    if self._done_key(r) not in done and id(r) not in seen:
                        seen.add(id(r))
                        miss.append(r)
        top = y
        c.create_text(px(24), y + px(14), anchor='w', text='지금', fill=COLORS['good'], font=FONT_B)
        x = px(70)
        t = c.create_text(x, y + px(14), anchor='w', fill=COLORS['fg'], font=FONT_BIG,
                          text=f'{act_no}장 · {visits[0]["step"].get("zone_kr")}')
        x = c.bbox(t)[2] + px(14)

        def next_text(v):
            if v['next']:
                return '다음: ' + v['next'].get('zone_kr', '') + ('  (마을·순간이동)' if v['next'].get('from_town') else '')
            return v['next_note'] or ''

        if len(visits) == 1:                   # one visit: the next zone is known
            if next_text(visits[0]):
                c.create_text(x, y + px(14), anchor='w', fill=COLORS['gold'], font=FONT_B, text='→ ' + next_text(visits[0]))
            y += px(32)
            if visits[0]['step'].get('do_kr'):
                t = c.create_text(px(24), y, anchor='nw', text='할 일: ' + visits[0]['step']['do_kr'], fill='#c3ccd9',
                                  font=SMALL, width=W - px(60))
                y = _bottom(c, t) + px(4)
        else:                                  # same area twice: the log can't tell which visit, so show both
            c.create_text(x, y + px(14), anchor='w', fill=COLORS['gold'], font=FONT_B,
                          text='→ 다음: 퀘스트 진행에 따라 달라요 (게임 퀘스트 표시 확인)')
            y += px(32)
            for k, v in enumerate(visits):
                label = '첫 방문' if k == 0 else ('다시 올 때' if len(visits) == 2 else f'{k + 1}번째 방문')
                t = c.create_text(px(24), y, anchor='nw', fill='#c3ccd9', font=SMALL, width=W - px(60),
                                  text=f'{label}: {v["step"].get("do_kr") or ""}  →  {next_text(v)}')
                y = _bottom(c, t) + px(3)
        if miss:
            t = c.create_text(px(24), y, anchor='nw', fill=COLORS['warn'], font=FONT_B, width=W - px(60),
                              text='지금 안 챙기면 돌아와야 해요: ' + ' · '.join(T.reward_look(r)['short'] for r in miss))
            y = _bottom(c, t) + px(4)
        box = c.create_rectangle(px(10), top - px(4), W - px(10), y + px(6), outline=COLORS['good'], width=2,
                                 fill='#16241c')
        c.tag_lower(box)
        return y + px(16)

    def _route_group(self, c, x0, x1, y, cw, gap, g, act, done):
        """An any-order group: a framed box, one row per lane (lanes in any order, cards in a lane in order)."""
        optional = g.get('need') == 'optional'
        col = '#7d8799' if optional else '#5fc3e8'
        top = y
        y += px(10)
        t = c.create_text(x0 + px(12), y, anchor='nw', text=('◌ ' if optional else '⇄ ') + (g.get('title_kr') or '순서 자유'),
                          fill=col, font=FONT_B, width=x1 - x0 - px(24))
        y = _bottom(c, t) + px(2)
        if g.get('note_kr'):
            t = c.create_text(x0 + px(12), y, anchor='nw', text=g['note_kr'], fill=COLORS['dim'], font=SMALL,
                              width=x1 - x0 - px(24))
            y = _bottom(c, t)
        y += px(10)
        inner0 = x0 + px(12)
        cols = max(2, int((x1 - px(12) - inner0 + gap) // (cw + gap)))
        info = g.get('lane_info') or []
        for i, lane in enumerate(g.get('lanes') or []):
            li = info[i] if i < len(info) else None
            if li:                                     # recommended order + whether the story needs it (4장 섬)
                story = {'required': ('스토리 필수', COLORS['gold']), 'no': ('스토리엔 불필요', '#8a93a6'),
                         'unconfirmed': ('스토리 필수 미확인', '#f0954a')}.get(li.get('story'), ('', COLORS['dim']))
                r = _chip(c, inner0, y + px(8), f'추천 {i + 1}', '#5fc3e8', FONT_B)
                if story[0]:
                    r = _chip(c, r + px(6), y + px(8), story[0], story[1])
                if li.get('note_kr'):
                    c.create_text(r + px(8), y + px(8), anchor='w', text=li['note_kr'], fill=COLORS['dim'], font=SMALL)
                y += px(22)
                lane = [dict(st, _no_num=True) for st in lane]
            y = self._route_rows(c, inner0, y, cw, gap, cols, lane, act, done, arrow_out=False) + px(12)
        box = c.create_rectangle(x0, top, x1, y, outline=col, width=2, fill='#161c27', dash=(6, 3) if optional else None,
                                 tags=('bgbox',))
        c.tag_lower(box)
        return y

    def _act_tip(self, e, r):
        rows = [(r.get('zone_kr', ''), 'gold'), ('할 일: ' + r.get('do_kr', ''), ''),
                ('보상: ' + r.get('reward_kr', ''), 'good')]
        for o in (r.get('choice') or {}).get('options') or []:
            rows.append(('   ◇ ' + o, 'blue'))
        if (r.get('choice') or {}).get('options'):     # 1.0: picked rewards can be swapped later (review 21a7c78)
            rows.append(('받은 뒤에도 패시브 반환 화면(캐릭터 그림 둘레 아이콘)에서 바꿀 수 있어요', 'dim'))
        if r.get('note_kr'):
            rows.append(('※ ' + r['note_kr'], 'dim'))
        conf = T.conf_label(r.get('confidence'))
        if conf:
            rows.append((f'[{conf}]', 'warn'))
        rows.append(('누르면 챙김 표시', 'dim'))
        self.acts.show_tip(e, rows)

    # ------------------------------------------------------------------ 전직 포인트 흐름 · 엔드게임 보상
    def _draw_ascend(self, c, W):
        y = px(14)
        c.create_text(px(14), y, anchor='nw', text='전직 포인트 8점 모으기', fill=COLORS['gold'], font=FONT_BIG)
        y += px(40)
        steps = T.tips().get('ascendancy_points', [])
        n = max(1, len(steps))
        gap = px(36)
        bw = min(px(250), (W - px(30) - (n - 1) * gap) / n)
        if bw < px(170):                                   # narrow window: two per row
            n = 2
            bw = (W - px(30) - gap) / 2
        bh = px(230)
        bottom = y
        for i, s in enumerate(steps):
            row, col = divmod(i, n)
            x = px(14) + col * (bw + gap)
            yy = y + row * (bh + px(24))
            c.create_rectangle(x, yy, x + bw, yy + bh, fill=PANEL, outline='#c8a2ff', width=2)
            c.create_text(x + bw / 2, yy + px(28), text=f'{s.get("points")}점', fill='#c8a2ff',
                          font=(FONT[0], FONT[1] + 10, 'bold'))
            how = s.get('how_kr', '')
            items = (['Djinn Barya'] if '바리야' in how else []) + (['Inscribed Ultimatum'] if '결전' in how else [])
            for j, name in enumerate(items):
                img = _icons(self).tip(name, px(46))
                if img is not None:
                    cx = x + bw / 2 + (j - (len(items) - 1) / 2) * px(84)
                    c.create_image(cx, yy + px(80), image=img)
                    if j:
                        c.create_text(cx - px(42), yy + px(80), text='또는', fill=COLORS['dim'], font=SMALL)
            c.create_text(x + bw / 2, yy + px(114), text=f'레벨 {s.get("level")} 즈음', fill=COLORS['gold'], font=SMALL)
            t = _wrap(c, x + bw / 2, yy + px(128), how, bw - px(16), SMALL, '#c4cad6')
            conf = T.conf_label(s.get('confidence'))
            if conf:
                _wrap(c, x + bw / 2, _bottom(c, t) + px(3), f'[{conf}]', bw - px(16), SMALL, COLORS['dim'])
            if col < n - 1 and i < len(steps) - 1:
                c.create_line(x + bw + px(5), yy + bh / 2, x + bw + gap - px(5), yy + bh / 2, fill=COLORS['gold'],
                              width=px(3), arrow='last', arrowshape=(px(10), px(12), px(5)))
            bottom = max(bottom, yy + bh)
        y = bottom + px(36)
        c.create_text(px(14), y, anchor='nw', text='엔드게임 탐험 영구 보상', fill=COLORS['gold'], font=FONT_BIG)
        y += px(44)
        boons = T.tips().get('endgame_permanent', [])
        colors = ['#e05555', '#58b4e8', '#9d7bff', '#e8b64c']
        glyph = ['생명', '저항', '정신', '패시브']
        bw = min(px(230), (W - px(30)) / max(1, len(boons)))
        low = y
        for i, b in enumerate(boons):
            x = px(14) + i * bw + bw / 2
            col = colors[i % len(colors)]
            c.create_oval(x - px(30), y, x + px(30), y + px(60), fill=PANEL, outline=col, width=3)
            c.create_text(x, y + px(30), text=glyph[i % len(glyph)], fill=col, font=FONT_B)
            t = _wrap(c, x, y + px(68), b.get('kr', ''), bw - px(10), FONT_B)
            low = max(low, _bottom(c, _wrap(c, x, _bottom(c, t) + px(2), b.get('effect_kr', ''), bw - px(10), SMALL,
                                            COLORS['good'])))
        return low + px(30)

    # ------------------------------------------------------------------ 목걸이 주입
    def _build_instill(self):
        f = tk.Frame(self.nb, bg=BG)
        self.nb.add(f, text='목걸이 주입 (액체 감정)')
        top = tk.Frame(f, bg=BG)
        top.pack(fill='x', pady=(6, 4))
        tk.Label(top, text='찾기:', bg=BG, fg=COLORS['fg'], font=FONT).pack(side='left', padx=(4, 4))
        self.q = tk.StringVar()
        e = tk.Entry(top, textvariable=self.q, width=22, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                     insertbackground=COLORS['fg'], font=FONT)
        e.pack(side='left', ipady=3)
        e.bind('<Return>', lambda _e: self.ins.redraw())
        button(top, '찾기', lambda: self.ins.redraw()).pack(side='left', padx=4)
        button(top, '시세 다시 계산 (poe.ninja)', self.refresh_prices).pack(side='left', padx=4)
        self.price_info = tk.StringVar(value=f'가격: {T.instill().get("meta", {}).get("fetched", "")} 기준 (저장된 값)')
        tk.Label(top, textvariable=self.price_info, bg=BG, fg=COLORS['dim'], font=SMALL).pack(side='left', padx=6)
        self.ins = _Scroll(f, self._draw_instill)
        self.ins.pack(fill='both', expand=True)

    def _nodes(self):
        b = getattr(self.state, 'build', None)
        build = set(getattr(b, 'nodes', None) or []) if b else set()
        mine = set()
        try:
            cls = b.class_name if b and b.class_name else None
            if cls:
                from .. import builds_store, my_tree_store
                cur = builds_store.current()
                mine = my_tree_store.load(f'{cur["id"]}:{cls}' if cur else cls)
        except Exception:
            mine = set()
        return build, mine

    def _cost(self, rec):
        src = getattr(self, 'live_from', None)
        lg = getattr(getattr(self.state, 'settings', None), 'league', '') or 'Standard'
        live = self.live if src and src[0] == lg else None      # another league's prices are never shown
        div, ex = T.recipe_cost(rec, live)
        if div is None:
            return '가격 없음'
        if ex is not None and div < 1:
            return f'약 {ex:,.0f} 엑잘'
        return f'약 {div:.2f} 디바인'

    def _notable_img(self, rec, size):
        """The passive's own picture in its notable frame (tree art), or None."""
        try:
            tree = self.state.get_tree()
            from . import tree_art as tart
            root = self.winfo_toplevel()
            art = getattr(root, '_tree_art', None)
            if art is None:
                art = root._tree_art = tart.Art(root)
            for k in rec.get('tree_ids') or []:
                n, raw = tree.nodes.get(str(k)), tree.raw.get(str(k)) or {}
                if n is None:
                    continue
                fimg, iimg = art.node(tart.kind_of(n, raw), 'on', raw.get('icon'), size)
                return art.combo(fimg, iimg)
        except Exception:
            return None
        return None

    def _draw_instill(self, c, W):
        build, mine = self._nodes()
        q = self.q.get().strip()
        y = px(8)
        t = c.create_text(px(14), y, anchor='nw', width=W - px(30), fill=COLORS['dim'], font=SMALL,
                          text='엔드게임에서 열려요 (이상한 투영 퀘스트 → 환영 지도 보스 5번 → 시든 버드나무). '
                               '감정 3개를 1 → 2 → 3 순서대로 넣어야 해요. 트리에 이미 찍은 패시브는 넣어도 효과가 없어요.')
        y = _bottom(c, t) + px(10)
        if q:
            recs = [(r, '') for r in T.search(q, limit=40)]
            title = f'"{q}" 찾은 조합 {len(recs)}개' + (' (40개까지)' if len(recs) >= 40 else '')
        else:
            recs = []
            for p in T.instill().get('deadeye_ice_shot_picks', []):
                found = T.by_name(p.get('en')) or [dict(p, tree_ids=[])]
                why = f'{T.TIER_KR.get(p.get("tier"), "")} · {p.get("why_kr", "")}'
                if p.get('usage_pct'):
                    why += f' (사용 {p["usage_pct"]}%)'
                recs.append((dict(found[0], emotions=p.get('emotions') or found[0].get('emotions')), why))
            title = '얼음 사격 데드아이 추천 (poe.ninja 사용 비율 기준)'
        c.create_text(px(14), y, anchor='nw', text=title, fill=COLORS['gold'], font=FONT_BIG)
        y += px(36)
        for rec, why in recs:
            y = self._recipe_row(c, W, y, rec, why, build, mine) + px(10)
        if not q:
            t = c.create_text(px(14), y + px(4), anchor='nw', fill=COLORS['dim'], font=SMALL, width=W - px(30),
                              text=f'전체 조합 {len(T.instill().get("recipes", []))}개: 위 찾기 칸에 패시브 이름이나 효과(냉기, 회피 ...), '
                                   '감정 이름을 넣어 보세요.')
            y = _bottom(c, t) + px(10)
        return y

    def _recipe_row(self, c, W, y, rec, why, build, mine):
        x = px(22)
        ic = _icons(self)
        for i, em in enumerate(rec.get('emotions') or []):
            cx = x + px(32)
            img = ic.tip(em, px(50))
            if img is not None:
                c.create_image(cx, y + px(38), image=img)
            else:
                c.create_oval(cx - px(20), y + px(18), cx + px(20), y + px(58), outline=COLORS['dim'])
            c.create_oval(cx - px(32), y + px(8), cx - px(14), y + px(26), fill=COLORS['gold'], outline='')
            c.create_text(cx - px(23), y + px(17), text=str(i + 1), fill='#0f141d', font=SMALL)
            c.create_text(cx, y + px(68), text=T.emotion_kr(em), width=px(82), fill=COLORS['dim'], font=SMALL,
                          anchor='n', justify='center')
            x += px(74)
            if i < 2:
                c.create_text(x + px(4), y + px(38), text='→', fill=COLORS['gold'], font=FONT_BIG)
                x += px(16)
        c.create_text(x + px(16), y + px(38), text='⇒', fill=COLORS['gold'], font=(FONT[0], FONT[1] + 8, 'bold'))
        x += px(40)
        img = self._notable_img(rec, px(64))
        if img is not None:
            c.create_image(x + px(34), y + px(40), image=img)
            c._keep.append(img)
        else:
            c.create_oval(x + px(8), y + px(14), x + px(60), y + px(66), outline=COLORS['gold'], width=2)
        tx = x + px(80)
        tw = W - tx - px(24)
        c.create_text(tx, y + px(10), anchor='nw', text=rec.get('kr', ''), fill=COLORS['fg'], font=FONT_BIG)
        c.create_text(W - px(20), y + px(12), anchor='ne', text=self._cost(rec), fill=COLORS['gold'], font=FONT_B)
        lines = T.effect_lines(rec) or ['효과: 한국어 설명이 없어요 (게임에서 확인)']
        t = c.create_text(tx, y + px(36), anchor='nw', text='\n'.join(lines), width=tw, fill=COLORS['good'], font=SMALL)
        yb = _bottom(c, t)
        if why:
            yb = _bottom(c, c.create_text(tx, yb + px(3), anchor='nw', text=why, width=tw, fill=COLORS['dim'], font=SMALL))
        note = T.taken_note(rec, build, mine)
        if note:
            yb = _bottom(c, c.create_text(tx, yb + px(3), anchor='nw', text='⚠ ' + note, width=tw, fill=COLORS['warn'],
                                          font=SMALL))
        bottom = max(y + px(96), yb + px(10))
        box = c.create_rectangle(px(8), y, W - px(8), bottom, fill=PANEL, outline=LINE)
        c.tag_lower(box)
        return bottom

    def refresh_prices(self):
        lg = getattr(getattr(self.state, 'settings', None), 'league', '') or 'Standard'

        def work():
            from ..market import prices
            t = prices.exchange(prices.ninja_league(lg), 'Delirium')
            if t.get('_unit') != 'divine':
                raise RuntimeError('poe.ninja 단위가 디바인이 아니에요')
            out = {k: v for k, v in t.items() if not k.startswith('_')}
            out['_ex_per_div'] = (t.get('_rates') or {}).get('exalted')
            return out

        asked = time.strftime('%H:%M')

        def now_league():
            return getattr(getattr(self.state, 'settings', None), 'league', '') or 'Standard'

        def done(p):
            if now_league() != lg:               # the league changed while waiting: this answer is not for it
                self.price_info.set(f'{lg} 시세가 늦게 와서 버렸어요. 다시 눌러 주세요.')
                return
            self.live, self.live_from = p, (lg, asked)
            self.price_info.set(f'가격: poe.ninja {lg} 리그 · {asked} 받음')
            self.ins.redraw()

        def fail(msg):
            src = getattr(self, 'live_from', None)
            if self.live and src and src[0] == now_league():
                using = f'{src[0]} 리그 {src[1]} 값 그대로'
            else:
                self.live, self.live_from = None, None
                using = f'앱에 든 {T.instill().get("meta", {}).get("fetched", "")} 값'
                self.ins.redraw()
            self.price_info.set(f'시세를 못 받았어요 ({using} 보여줘요): {msg}')
        run_bg(self, work, done, fail=fail, state=self.state, busy='poe.ninja에서 액체 감정 시세 받는 중...')

    # ------------------------------------------------------------------ 팁 카드
    CAT_COL = {'저항': '#58b4e8', '엔드게임 첫날': '#e8b64c', '죽음과 부활': '#e05555', '경로석': '#7fd1a8',
               '전직': '#c8a2ff', '패시브': '#e8b64c', '젬': '#6fd08c', '장비와 화폐': '#f0c060',
               '목걸이 주입': '#9d7bff', '엔드게임 영구 보상': '#e8b64c'}

    def _build_tips(self):
        f = tk.Frame(self.nb, bg=BG)
        self.nb.add(f, text='각종 팁')
        top = tk.Frame(f, bg=BG)
        top.pack(fill='x', pady=(6, 4))
        tk.Label(top, text='찾기:', bg=BG, fg=COLORS['fg'], font=FONT).pack(side='left', padx=(4, 4))
        self.tq = tk.StringVar()
        e = tk.Entry(top, textvariable=self.tq, width=22, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                     insertbackground=COLORS['fg'], font=FONT)
        e.pack(side='left', ipady=3)
        e.bind('<Return>', lambda _e: self.tp.redraw())
        button(top, '찾기', lambda: self.tp.redraw()).pack(side='left', padx=4)
        self.tp = _Scroll(f, self._draw_tips)
        self.tp.pack(fill='both', expand=True)

    def _draw_tips(self, c, W):
        q = self.tq.get().strip().casefold()
        all_tips = T.tips().get('tips', [])
        order = list(dict.fromkeys(t.get('category') for t in all_tips))
        cols = 3 if W >= px(1000) else 2 if W >= px(620) else 1
        cw = (W - px(16) - (cols - 1) * px(10)) / cols
        y = px(8)
        for cat in order:
            items = [t for t in all_tips if t.get('category') == cat and (not q or q in (
                t.get('title_kr', '') + ' ' + t.get('body_kr', '') + ' ' + (cat or '')).casefold())]
            if not items:
                continue
            col = self.CAT_COL.get(cat, COLORS['gold'])
            c.create_oval(px(10), y + px(3), px(28), y + px(21), fill=col, outline='')
            c.create_text(px(36), y + px(12), anchor='w', text=cat, fill=col, font=FONT_BIG)
            y += px(32)
            row_top, row_bottom = y, y
            for i, t in enumerate(items):
                k = i % cols
                if k == 0 and i:
                    row_top = row_bottom + px(10)
                x = px(8) + k * (cw + px(10))
                row_bottom = max(row_bottom, self._tip_card(c, x, row_top, cw, t, col))
            y = row_bottom + px(20)
        return y

    def _tip_card(self, c, x, y, w, t, col):
        title = c.create_text(x + px(16), y + px(10), anchor='nw', text=t.get('title_kr', ''), width=w - px(28),
                              fill=COLORS['fg'], font=FONT_B)
        yb = _bottom(c, title)
        stage = T.STAGE_KR.get(t.get('stage'), '')
        unsure = T.conf_label(t.get('confidence')) == '확인 필요'
        yb = _bottom(c, c.create_text(x + px(16), yb + px(4), anchor='nw', text=stage + ('  · 확인 필요' if unsure else ''),
                                      fill=COLORS['warn'] if unsure else COLORS['dim'], font=SMALL))
        yb = _bottom(c, c.create_text(x + px(16), yb + px(6), anchor='nw', text=t.get('body_kr', ''), width=w - px(28),
                                      fill='#c4cad6', font=SMALL))
        keys = [k for k in t.get('sources') or [] if T.source_url(k).startswith('http')]
        if keys:
            link = c.create_text(x + px(16), yb + px(6), anchor='nw', text=f'출처: {T.source_label(keys[0])} ›',
                                 fill='#6fa8dc', font=SMALL)
            c.tag_bind(link, '<Button-1>', lambda _e, u=T.source_url(keys[0]): webbrowser.open(u))
            c.tag_bind(link, '<Enter>', lambda _e: c.configure(cursor='hand2'))
            c.tag_bind(link, '<Leave>', lambda _e: c.configure(cursor=''))
            yb = _bottom(c, link)
        bottom = yb + px(10)
        box = c.create_rectangle(x, y, x + w, bottom, fill=PANEL, outline=LINE)
        stripe = c.create_rectangle(x, y, x + px(5), bottom, fill=col, outline='')
        c.tag_lower(stripe)
        c.tag_lower(box)
        return bottom
