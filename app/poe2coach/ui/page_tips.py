"""팁 탭: 그림으로 보는 막별 퀘스트 지도(꼭 챙길 영구 보상), 전직 포인트 흐름, 목걸이 주입(액체 감정 3개 → 패시브),
각종 팁 카드. 긴 설명은 마우스를 올리면 나와요 (user 2026-12-22: "텍스트보다 이미지 도식화").

자료는 앱에 들어 있는 data/tips.json, data/instill.json (2026-12-22 기준). 인터넷은 "시세 다시 계산"을 누를 때만
poe.ninja에 써요. 게임 화면·클립보드는 읽지 않아요."""
from __future__ import annotations

import re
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
CAT_COL = {'스토리': '#e8b64c', '영구 보상': '#6fd08c', '전직': '#b48cff', '선택': '#8fa0b8', '추천 들르기': '#8fc7a4'}
ROADC = '#8f7f55'                 # the road between cards: muted, so gold stays for "next" (review 8796a8f)
TITLE = (FONT[0], FONT[1] + 1, 'bold')


def _rrect(c, x0, y0, x1, y1, r, **kw):
    """A rounded rectangle (smoothed polygon)."""
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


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
        self._open_sides = set()       # side trips opened by a click (details shown)
        wrap = tk.Frame(self.nb, bg=BG)
        self.acts_head = tk.Canvas(wrap, bg=BG, highlightthickness=0, height=px(80))
        self.acts_head.pack(fill='x')
        self.acts = _Scroll(wrap, self._draw_acts)
        self.acts.pack(fill='both', expand=True)
        self.nb.add(wrap, text='막별 퀘스트 지도')
        self.acts_head.bind('<Configure>', lambda _e: self._draw_head())
        for w in (self.acts_head, self.acts.c):
            w.bind('<Key>', self._key)
            w.bind('<Button-1>', lambda e: e.widget.focus_set(), add='+')
        self.asc = _Scroll(self.nb, self._draw_ascend)
        self.nb.add(self.asc, text='전직 포인트 · 엔드게임 보상')
        self._build_instill()
        self._build_tips()
        state.on_build(lambda *_a: (self.ins.redraw(), self._redraw_all()))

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
        self._redraw_all(anchor=True)              # header tab counts change too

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
            g = lk['glyph'] or '★'
            small = rad < px(18)                       # small map badges: shorter glyph + small letters so it fits
            if small and len(g) > 3:
                g = g.lstrip('+')
            c.create_text(x, y, text=g, fill=col, tags=tag,
                          font=(FONT[0], FONT[1] - (3 if len(g) > 2 else 1), 'bold') if small else FONT_B)
        if lk['choice'] and rad >= px(20):          # small badges: the label beside says "하나 선택"
            c.create_rectangle(x + rad - px(12), y - rad - px(8), x + rad + px(18), y - rad + px(10),
                               fill='#3a3220', outline=COLORS['gold'], tags=tag)
            c.create_text(x + rad + px(3), y - rad + px(1), text='택1', fill=COLORS['gold'], font=SMALL, tags=tag)
        if done:
            c.create_oval(x + rad - px(12), y + rad - px(12), x + rad + px(8), y + rad + px(8), fill=COLORS['good'],
                          outline='', tags=tag)
            c.create_text(x + rad - px(2), y + rad - px(2), text='✓', fill='#0f141d', font=FONT_B, tags=tag)
        return lk

    # ---- act tabs, fixed header (review 8796a8f: one act at a time, "지금 → 다음" always on top) -----------------
    def _acts_list(self):
        return T.tips().get('campaign_rewards', {}).get('acts', [])

    def _act_no(self):
        nums = [a.get('act') for a in self._acts_list()]
        n = getattr(self.state.settings, 'tips_act', 1)
        return n if n in nums else (nums[0] if nums else 1)

    def _follow(self):
        return bool(getattr(self.state.settings, 'tips_follow', True))

    def _save(self):
        try:
            self.state.settings.save()
        except Exception:
            pass

    def _here(self):
        zone = getattr(self.state, 'zone', None)
        return T.where_on_route(zone) if zone else None

    def pick_act(self, n):
        """Act tab click: show that act and stop following the game log until "현재 지역으로" is pressed."""
        st = self.state.settings
        st.tips_act, st.tips_follow = n, False
        self._save()
        self._redraw_all(anchor=False)

    def go_here(self):
        pos = self._here()
        st = self.state.settings
        st.tips_follow = True
        if pos:
            st.tips_act = pos['act']
        self._save()
        self._redraw_all(anchor=False)
        self._scroll_to('here')

    def _scroll_y(self, y):
        c = self.acts.c
        try:
            H = float(str(c.cget('scrollregion')).split()[3])
        except (IndexError, ValueError):
            return
        c.yview_moveto(max(0.0, y) / max(H, 1.0))

    def _scroll_to(self, tag):
        bb = self.acts.c.bbox(tag)
        if bb:
            self._scroll_y(bb[1] - px(50))

    def _redraw_all(self, anchor=True):
        """Redraw header + map. With anchor, the card at the top of the view stays where it was (a toggle or a zone
        change that folds rows above must not make the view jump)."""
        c = self.acts.c
        keep = None
        if anchor:
            top = c.canvasy(0)
            best = None
            for item in c.find_withtag('card'):
                key = next((t for t in c.gettags(item) if t.startswith('k_')), None)
                bb = c.bbox(item)
                if key and bb and bb[3] > top and (best is None or bb[1] < best[1]):
                    best = (key, bb[1])
            if best:
                keep = (best[0], best[1] - top)
        self._draw_head()
        self.acts.redraw()
        if keep and c.bbox(keep[0]):
            self._scroll_y(c.bbox(keep[0])[1] - keep[1])
        elif not anchor:
            self._scroll_y(0)

    def _key(self, e):
        k = (e.char or '').lower()
        if k.isdigit() and any(a.get('act') == int(k) for a in self._acts_list()):
            self.pick_act(int(k))
        elif k == 'h':
            self._toggle_optional()
        elif k == 'g':
            self.go_here()

    def _head_button(self, h, x_right, y, text, col, cmd, tag):
        """A small framed button drawn right-aligned at x_right; returns its left edge."""
        t = h.create_text(x_right - px(10), y, anchor='e', text=text, fill=col, font=FONT_B, tags=tag)
        bb = h.bbox(t)
        r = _rrect(h, bb[0] - px(10), y - px(13), x_right, y + px(13), px(6), fill=PANEL, outline=LINE, tags=tag)
        h.tag_raise(t, r)
        h.addtag_withtag('hbtn', tag)
        h.tag_bind(tag, '<Button-1>', lambda _e: cmd())
        h.tag_bind(tag, '<Enter>', lambda _e: h.configure(cursor='hand2'))
        h.tag_bind(tag, '<Leave>', lambda _e: h.configure(cursor=''))
        return bb[0] - px(10)

    def _draw_head(self):
        h = self.acts_head
        h.delete('all')
        W = max(h.winfo_width(), px(600))
        done = self._done()
        cur = self._act_no()
        pos = self._here()
        self._zone_drawn = getattr(self.state, 'zone', None)
        y = px(20)
        # right side: buttons
        xr = W - px(6)
        xr = self._head_button(h, xr, y, 'ⓘ 도움말', COLORS['dim'], self._toggle_help, 'hb_help') - px(6)
        label = '☑ 선택 숨김' if self._hide_optional() else '☐ 선택 숨기기'
        xr = self._head_button(h, xr, y, label, COLORS['blue'], self._toggle_optional, 'hb_opt') - px(6)
        here_col = COLORS['good'] if pos else '#5c6880'
        follow = ' (따라가는 중)' if (pos and self._follow()) else ''
        xr = self._head_button(h, xr, y, '⌖ 현재 지역으로' + follow, here_col, self.go_here, 'hb_here') - px(6)
        # left side: act tabs with what's still to take
        x = px(6)
        for a in self._acts_list():
            n = a.get('act')
            rs = a.get('rewards', [])
            left = sum(1 for r in rs if self._done_key(r) not in done)
            sel = n == cur
            tag = f'acttab{n}'
            t = h.create_text(x + px(12), y, anchor='w', text=f'{n}장', font=FONT_B,
                              fill=COLORS['gold'] if sel else COLORS['fg'], tags=tag)
            r = h.bbox(t)[2] + px(6)
            if left:
                b = h.create_text(r + px(8), y, text=str(left), font=(FONT[0], FONT[1] - 2, 'bold'), fill='#141923',
                                  tags=tag)
                h.create_oval(r, y - px(8), r + px(16), y + px(8), fill='#c9a55a' if sel else '#7d8799', outline='',
                              tags=tag)
                h.tag_raise(b)
                r += px(16)
            else:
                h.create_text(r + px(6), y, text='✓', font=FONT_B, fill=COLORS['good'], tags=tag)
                r += px(12)
            box = _rrect(h, x, y - px(14), r + px(10), y + px(14), px(7), fill='#2a2414' if sel else PANEL,
                         outline=COLORS['gold'] if sel else LINE, width=2 if sel else 1, tags=tag)
            h.tag_lower(box)
            if pos and pos['act'] == n:                 # the act the character is in
                h.create_oval(r + px(4), y - px(14), r + px(12), y - px(6), fill=COLORS['good'], outline='', tags=tag)
            h.tag_bind(tag, '<Button-1>', lambda _e, n=n: self.pick_act(n))
            h.tag_bind(tag, '<Enter>', lambda _e: h.configure(cursor='hand2'))
            h.tag_bind(tag, '<Leave>', lambda _e: h.configure(cursor=''))
            x = r + px(16)
        # every act tab stays reachable: when the buttons don't fit beside the tabs, they get their own row
        # (review a6bc89a)
        y = px(50)
        if x > xr:
            h.move('hbtn', 0, px(32))
            y += px(32)
        width = W - px(30)
        if pos:
            act = next((a for a in self._acts_list() if a.get('act') == pos['act']), {})
            visits = pos['visits']
            miss, seen = [], set()
            for v in visits:
                st = v['step']
                for refs in [st.get('reward_refs')] + [sd.get('reward_refs') for sd in st.get('sides') or []]:
                    for r in T.rewards_of(act, refs):
                        if self._done_key(r) not in done and id(r) not in seen:
                            seen.add(id(r))
                            miss.append(r)
            h.create_text(px(10), y, anchor='w', text='지금', fill=COLORS['good'], font=FONT_B)
            t = h.create_text(px(48), y, anchor='w', fill=COLORS['fg'], font=(FONT[0], FONT[1] + 1, 'bold'),
                              text=f'{pos["act"]}장 · {visits[0]["step"].get("zone_kr")}')
            x = h.bbox(t)[2] + px(12)
            if len(visits) == 1:
                nx = self._next_text(visits[0])
            else:
                nx = '다음: 퀘스트 진행에 따라 달라요 (게임 퀘스트 표시 확인)'
            if h.bbox(t)[2] > W - px(10):           # long zone name: next goes on its own line
                x, y = px(48), _bottom(h, t) + px(10)
            if nx:
                t = h.create_text(x, y, anchor='w', fill=COLORS['gold'], font=FONT_B, text='→ ' + nx,
                                  width=W - x - px(10))
                if h.bbox(t)[3] - h.bbox(t)[1] > px(24):   # wrapped: keep it below, starting at the left
                    h.delete(t)
                    y = y + px(18)
                    t = h.create_text(px(48), y, anchor='nw', fill=COLORS['gold'], font=FONT_B, text='→ ' + nx,
                                      width=W - px(58))
                    x, y = px(48), _bottom(h, t) + px(10)
                else:
                    x = h.bbox(t)[2] + px(16)
            if miss:
                text = '지금 챙길: ' + ' · '.join(T.reward_look(r)['short'] for r in miss)
                t = h.create_text(x, y, anchor='w', fill=COLORS['warn'], font=FONT_B, text=text)
                if h.bbox(t)[2] > W - px(10):           # doesn't fit after the next zone: its own line
                    h.delete(t)
                    y = _bottom(h, h.find_all()[-1]) + px(10)
                    t = h.create_text(px(48), y, anchor='w', fill=COLORS['warn'], font=FONT_B, text=text,
                                      width=W - px(58))
            y = max(y + px(12), _bottom(h, t) + px(2))
            if len(visits) > 1:                         # same area twice: the log can't tell which visit
                for k, v in enumerate(visits):
                    label = '첫 방문' if k == 0 else ('다시 올 때' if len(visits) == 2 else f'{k + 1}번째 방문')
                    t = h.create_text(px(48), y + px(2), anchor='nw', fill='#c3ccd9', font=SMALL, width=width,
                                      text=f'{label}: {v["step"].get("do_kr") or ""}  →  {self._next_text(v)}')
                    y = _bottom(h, t) + px(2)
            else:
                y += px(4)
        else:
            zone = getattr(self.state, 'zone', None)
            text = ('지금 지역이 캠페인 지도 밖이에요 (마을·엔드게임). 마지막으로 본 장을 그대로 보여줘요.' if zone else
                    '게임 로그(Client.txt)로 지금 지역을 알면 여기에 "지금 → 다음 지역"과 지금 챙길 보상이 나와요.')
            t = h.create_text(px(10), y, anchor='w', fill=COLORS['dim'], font=SMALL, text=text, width=width)
            y = _bottom(h, t) + px(4)
        h.create_line(px(6), y + px(4), W - px(6), y + px(4), fill=LINE)
        h.configure(height=y + px(8))

    @staticmethod
    def _next_text(v):
        if v['next']:
            return '다음: ' + v['next'].get('zone_kr', '') + ('  (마을·순간이동)' if v['next'].get('from_town') else '')
        return v['next_note'] or ''

    def _toggle_help(self):
        self._help_open = not getattr(self, '_help_open', False)
        self.acts.redraw()
        if self._help_open:
            self._scroll_y(0)

    # ---- the map of the act picked on top -------------------------------------------------------------------------
    def _draw_acts(self, c, W):
        done = self._done()
        y = px(8)
        if getattr(self, '_help_open', False):
            who = self._profile()[1]
            lines = [f'✓ 표시는 지금 빌드({who})에만 저장돼요. 다른 캐릭터 빌드로 바꾸면 그 캐릭터 것이 따로 보여요.',
                     '번호 칸 = 메인 퀘스트 순서 (줄 끝에서 꺾인 화살표로 다음 줄에 이어져요). 파란 상자 = 순서 자유 구간: '
                     '갈래를 아무 순서로 끝내고 아래로 합류. 점선 화살표 + "마을" = 마을·순간이동으로 가는 곳.',
                     '칸 안 "└" 줄 = 곁길. [영구 보상] [전직]은 숨기지 않고, 보상 없는 곁길만 "선택 숨기기"로 숨겨요. 곁길 이름을 누르면 자세히.',
                     '☐ 네모 = 실제로 받거나 쓴 보상만 눌러서 ✓ (다시 누르면 취소). 위쪽 장 탭의 숫자 = 아직 안 챙긴 보상 수.',
                     '장 탭을 누르면 그 장에 머물러요. "현재 지역으로"를 누르면 게임 로그를 따라 지금 장으로 옮겨가요.',
                     '키보드: 1~6 = 장, H = 선택 숨기기, G = 현재 지역으로 (지도를 한 번 누른 뒤). 리그·탐험 지역은 뺐어요.']
            top = y
            y += px(8)
            for ln in lines:
                t = c.create_text(px(26), y, anchor='nw', text=ln, fill='#c3ccd9', font=SMALL, width=W - px(60))
                y = _bottom(c, t) + px(4)
            b = _rrect(c, px(12), top, W - px(12), y + px(6), px(8), fill='#18202d', outline=LINE)
            c.tag_lower(b)
            y += px(16)
        old = list(getattr(self.state.settings, 'tips_done', []) or [])
        if old:
            right = _chip(c, px(14), y + px(10), f'⤵ 예전 ✓ {len(old)}개를 이 빌드로 가져오기', COLORS['blue'])
            c.addtag_overlapping('takeold', px(14), y, right, y + px(20))
            c.tag_bind('takeold', '<Button-1>', lambda _e: self._take_old())
            y += px(30)
        n = self._act_no()
        act = next((a for a in self._acts_list() if a.get('act') == n), None)
        if not act:
            return y
        pos = self._here()
        self._next_areas = set()                        # the card the road goes to next: the only gold one
        if pos and len(pos['visits']) == 1 and pos['visits'][0]['next']:
            self._next_areas.add((pos['visits'][0]['next'].get('area'), pos['visits'][0]['next'].get('step')))
        y = self._act_summary(c, W, y, act, done)
        route = T.route_of(n)
        if route:
            return self._draw_route(c, W, y, act, route, done) + px(24)
        return self._draw_act(c, W, y, act, done) + px(24)

    def _act_summary(self, c, W, y, act, done):
        """Act title, this act's rewards, goals up to here vs what I really ticked (never "all done" by guess)."""
        c.create_text(px(16), y + px(14), anchor='w', text=act.get('title') or f'{act.get("act")}장',
                      fill=COLORS['gold'], font=FONT_BIG)
        x = px(80)
        for name, val, col in T.act_totals(act):
            x = _chip(c, x, y + px(14), f'{name} {val}', col) + px(6)
        rs_all = act.get('rewards', [])
        got = sum(1 for r in rs_all if self._done_key(r) in done)
        c.create_text(W - px(18), y + px(14), anchor='e', text=f'챙김 {got}/{len(rs_all)}',
                      fill=COLORS['good'] if rs_all and got == len(rs_all) else COLORS['dim'], font=FONT_B)
        y += px(32)
        cum = T.act_cumulative(act.get('act')) or {}
        mine = {'passive': 0, 'spirit': 0}
        for a in self._acts_list():
            for r in a.get('rewards', []):
                m = re.search(r'\+(\d+)', r.get('reward_kr', ''))
                if m and r.get('kind') in mine and self._done_key(r) in done:
                    mine[r['kind']] += int(m.group(1))
        tot = (T.tips().get('campaign_rewards', {}).get('totals') or {})
        text = (f'이 장까지 목표: 패시브 +{cum.get("passive", 0)} · 정신력 {cum.get("spirit", 0)}      '
                f'내가 ✓한 것: 패시브 +{mine["passive"]} · 정신력 {mine["spirit"]}      '
                f'(캠페인 전체: 패시브 +{tot.get("weapon_set_passive", "?")} · 정신력 +{tot.get("spirit", "?")})')
        t = c.create_text(px(16), y, anchor='nw', text=text, fill='#a7b0bf', font=SMALL, width=W - px(40))
        y = _bottom(c, t) + px(6)
        c.create_line(px(12), y, W - px(12), y, fill=LINE)
        return y + px(14)

    def _draw_route(self, c, W, y, act, route, done):
        x0, x1 = px(16), W - px(16)
        gap = px(30)
        cols = max(2, int((x1 - x0 + gap) // (px(196) + gap)))
        cw = (x1 - x0 - gap * (cols - 1)) / cols
        self._lay = {'x0': x0, 'x1': x1, 'gap': gap, 'cols': cols, 'cw': cw}
        prev, seq = None, []
        for st in route:
            if st.get('lanes'):
                if seq:
                    y, prev = self._route_rows(c, y, seq, act, done, prev)
                    y += px(30)
                    seq = []
                y, prev = self._route_group(c, y, st, act, done, prev)
                y += px(30)
            else:
                seq.append(st)
        if seq:
            y, prev = self._route_rows(c, y, seq, act, done, prev)
        return y

    def _road(self, c, xa, ya, xb, yb, from_town):
        """The road from the end of one row (or box) to the start of the next: down, across, down into the card."""
        ym = yb - px(13)
        kw = {'fill': ROADC, 'width': 2, 'dash': (4, 3) if from_town else None}
        if abs(xa - xb) < 2:
            c.create_line(xa, ya + px(2), xb, yb - px(2), arrow='last', arrowshape=(8, 9, 4), **kw)
        else:
            c.create_line(xa, ya + px(2), xa, ym, xb, ym, xb, yb - px(2), arrow='last', arrowshape=(8, 9, 4), **kw)
        if from_town:
            c.create_text((xa + xb) / 2, ym - px(8), text='마을', fill=COLORS['dim'], font=(FONT[0], FONT[1] - 2))

    def _route_rows(self, c, y, steps, act, done, prev, x0=None, cw=None, cols=None, gap=None):
        """Cards left to right in every row; the road turns down at the row end into the next row's first card."""
        L = self._lay
        x0 = L['x0'] if x0 is None else x0
        cw, cols, gap = cw or L['cw'], cols or L['cols'], gap or L['gap']
        for i in range(0, len(steps), cols):
            row = steps[i:i + cols]
            bottom, spots = y, []
            for j, st in enumerate(row):
                x = x0 + j * (cw + gap)
                b = self._route_card(c, x, y, cw, st, act, done)
                spots.append((x, b, st))
                bottom = max(bottom, b)
            if prev:
                self._road(c, prev[0], prev[1], spots[0][0] + cw / 2, y, spots[0][2].get('from_town'))
            for (xa, _ba, _sa), (xb, _bb, sb) in zip(spots, spots[1:]):
                self._route_arrow(c, xa + cw + px(3), xb - px(3), y + px(21), sb.get('from_town'))
            xl, bl, _s = spots[-1]
            prev = (xl + cw / 2, bl)
            y = bottom + px(30)
        return y - px(30), prev

    def _route_arrow(self, c, xa, xb, y, from_town):
        if xb - xa < px(8):
            return
        c.create_line(xa, y, xb, y, fill=ROADC, width=2, arrow='last', arrowshape=(8, 9, 4),
                      dash=(4, 3) if from_town else None)
        if from_town:
            c.create_text((xa + xb) / 2, y - px(9), text='마을', fill=COLORS['dim'], font=(FONT[0], FONT[1] - 2))

    def _bind_reward(self, c, tag, r):
        c.tag_bind(tag, '<Motion>', lambda e, r=r: self._act_tip(e, r))
        c.tag_bind(tag, '<Enter>', lambda e, r=r: (c.configure(cursor='hand2'), self._act_tip(e, r)))
        c.tag_bind(tag, '<Leave>', lambda _e: (c.configure(cursor=''), self.acts.after(60, self.acts._leave)))
        c.tag_bind(tag, '<Button-1>', lambda _e, r=r: self._toggle_done(r))

    def _reward_rows(self, c, x, yy, w, act, refs, done, tagbase):
        """What to do first, then what it gives: "☐ 베이라 처치" / "(icon) 냉기 저항 +10%". The whole block ticks."""
        for k, r in enumerate(T.rewards_of(act, refs)):
            tag = f'{tagbase}_{k}'
            got = self._done_key(r) in done
            top = yy
            bs = px(14)
            c.create_rectangle(x, yy + px(2), x + bs, yy + px(2) + bs, outline=COLORS['good'] if got else '#8a93a6',
                               width=2, fill=COLORS['good'] if got else PANEL, tags=tag)
            if got:
                c.create_text(x + bs / 2, yy + px(2) + bs / 2, text='✓', fill='#141923', font=SMALL, tags=tag)
            t = c.create_text(x + bs + px(7), yy, anchor='nw', text=r.get('do_kr') or '보상 받기', tags=tag,
                              fill='#8a93a6' if got else COLORS['fg'], font=FONT, width=w - bs - px(7))
            yy = _bottom(c, t) + px(3)
            rad = px(13)
            cx, cy = x + bs + px(7) + rad, yy + rad
            lk = self._reward_icon(c, cx, cy, r, got, tag, rad=rad)
            t = c.create_text(cx + rad + px(6), cy, anchor='w', text=lk['short'], tags=tag,
                              fill='#8a93a6' if got else lk['color'], font=FONT_B, width=w - bs - 2 * rad - px(20))
            yy = max(cy + rad, _bottom(c, t)) + px(6)
            hit = c.create_rectangle(x - px(2), top - px(2), x + w, yy - px(2), outline='', fill='', tags=tag)
            c.tag_lower(hit)
            self._bind_reward(c, tag, r)
        return yy

    def _route_card(self, c, x, y, w, st, act, done):
        """One zone card: number + name, chips, main goal, must-do actions with their rewards, side trips folded in.
        Neutral frame; green = where I am, gold = the next stop (review 8796a8f). Returns the bottom."""
        pad = px(10)
        town = st.get('town')
        here = bool(st.get('area')) and st.get('area') == getattr(self.state, 'zone', None)
        nxt = (st.get('area'), st.get('step')) in getattr(self, '_next_areas', set())
        key = f'k_{act.get("act")}_{st.get("area")}_{st.get("step")}'
        tx = x + pad
        if st.get('step') and not st.get('_no_num'):
            n = str(st['step'])
            r = px(10) + px(3) * (len(n) - 1)
            c.create_oval(tx, y + pad + px(11) - r, tx + 2 * r, y + pad + px(11) + r,
                          fill='#2b3548' if not (here or nxt) else (COLORS['good'] if here else COLORS['gold']),
                          outline='')
            c.create_text(tx + r, y + pad + px(11), text=n, font=(FONT[0], FONT[1] - 1, 'bold'),
                          fill='#141923' if (here or nxt) else COLORS['fg'])
            tx += 2 * r + px(7)
        title = st.get('zone_kr') or st.get('zone_en') or st.get('area', '')
        t = c.create_text(tx, y + pad + px(11), anchor='w', text=title, font=TITLE,
                          fill='#a7b0bf' if town else COLORS['fg'], width=x + w - pad - tx)
        yy = _bottom(c, t) + px(4)
        chips = []
        if here:
            pos = T.where_on_route(st['area'])
            chips.append(('지금 여기?' if pos and len(pos['visits']) > 1 else '지금 여기', COLORS['good']))
        elif nxt:
            chips.append(('다음', COLORS['gold']))
        if town:
            chips.append(('마을', '#8a93a6'))
        chips += [(n, CAT_COL[n]) for n in T.step_category(st, act) if n != '스토리']
        cx = x + pad
        for name, col in chips:
            cx = _chip(c, cx, yy + px(8), name, col, (FONT[0], FONT[1] - 2)) + px(4)
        if chips:
            yy += px(20)
        do = st.get('do_kr') or ''
        if do:
            t = c.create_text(x + pad, yy, anchor='nw', text=do, fill='#c9d2df', font=FONT, width=w - 2 * pad)
            yy = _bottom(c, t) + px(3)
        if st.get('must_kill_kr'):
            t = c.create_text(x + pad, yy, anchor='nw', text='보스 · ' + st['must_kill_kr'], fill='#a7b0bf',
                              font=SMALL, width=w - 2 * pad)
            yy = _bottom(c, t) + px(3)
        if st.get('reward_refs'):
            yy = self._reward_rows(c, x + pad, yy + px(3), w - 2 * pad, act, st.get('reward_refs'), done,
                                   f'rt_{act.get("act")}_{st.get("step") or st.get("area")}')
        for sd in st.get('sides') or []:
            yy = self._side_row(c, x + pad, yy, w - 2 * pad, sd, act, done)
        bottom = yy + pad - px(2)
        col = COLORS['good'] if here else (COLORS['gold'] if nxt else '#34405a')
        rect = _rrect(c, x, y, x + w, bottom, px(8), fill=PANEL, outline=col, width=2 if (here or nxt) else 1,
                      tags=('card', key) + (('here',) if here else ()))
        c.tag_lower(rect)
        c.tag_lower('bgbox')
        return bottom

    def _side_row(self, c, x, yy, w, sd, act, done):
        """A side trip folded into its zone card: "└ [영구 보상] 프레이쏜 ▸". Rewards and 전직 always shown;
        reward-less ones hide with "선택 숨기기"; the name opens the details."""
        cats = T.step_category(sd, act, side=True)
        keep = bool(sd.get('reward_refs')) or '전직' in cats
        if self._hide_optional() and not keep:
            return yy
        skey = f'{act.get("act")}_{sd.get("area")}'
        opened = skey in self._open_sides
        tag = f'sd_{skey}'
        c.create_line(x, yy + px(3), x + w, yy + px(3), fill='#2a3346')
        yy += px(8)
        t = c.create_text(x, yy + px(9), anchor='w', text='└', fill='#7d8799', font=FONT, tags=tag)
        cx = c.bbox(t)[2] + px(4)
        for name in cats:
            cx = _chip(c, cx, yy + px(9), name, CAT_COL.get(name, '#8a93a6'), (FONT[0], FONT[1] - 2)) + px(4)
        t = c.create_text(cx + px(2), yy + px(9), anchor='w', tags=tag, font=FONT_B if keep else FONT,
                          text=(sd.get('zone_kr') or sd.get('area', '')) + (' ▾' if opened else ' ▸'),
                          fill=COLORS['fg'] if keep else '#a7b0bf')
        hit = c.create_rectangle(x, yy - px(1), x + w, yy + px(19), outline='', fill='', tags=tag)
        c.tag_lower(hit)
        c.tag_bind(tag, '<Button-1>', lambda _e, k=skey: self._toggle_side(k))
        c.tag_bind(tag, '<Enter>', lambda _e: c.configure(cursor='hand2'))
        c.tag_bind(tag, '<Leave>', lambda _e: c.configure(cursor=''))
        yy += px(22)
        if opened:
            for text in (sd.get('do_kr'), sd.get('why_kr'),
                         ('→ ' + ' → '.join(sd['then_kr'])) if sd.get('then_kr') else None,
                         ('보스 · ' + sd['must_kill_kr']) if sd.get('must_kill_kr') else None):
                if text:
                    t = c.create_text(x + px(14), yy, anchor='nw', text=text, fill='#a7b0bf', font=SMALL,
                                      width=w - px(14))
                    yy = _bottom(c, t) + px(2)
        if sd.get('reward_refs'):
            yy = self._reward_rows(c, x + px(14), yy + px(2), w - px(14), act, sd.get('reward_refs'), done,
                                   f'rs_{skey}')
        return yy

    def _toggle_side(self, k):
        if k in self._open_sides:
            self._open_sides.discard(k)
        else:
            self._open_sides.add(k)
        self._redraw_all(anchor=True)

    def _hide_optional(self):
        return bool(getattr(self.state.settings, 'tips_hide_optional', False))

    def _toggle_optional(self):
        st = self.state.settings
        st.tips_hide_optional = not self._hide_optional()
        self._save()
        self._redraw_all(anchor=True)

    def zone_changed(self):
        """Client.txt said the character entered another area: move the marks (no screen read). Follows into the
        new act only while following is on; a hand-picked act stays (review 8796a8f)."""
        if getattr(self, '_zone_drawn', None) == getattr(self.state, 'zone', None):
            return
        try:
            pos = self._here()
            if pos and self._follow() and pos['act'] != self._act_no():
                self.state.settings.tips_act = pos['act']
                self._save()
                self._redraw_all(anchor=False)
                self._scroll_to('here')
            else:
                self._redraw_all(anchor=True)
        except Exception:
            pass

    def _route_group(self, c, y, g, act, done, prev):
        """An any-order part: way in -> lanes side by side (each lane keeps its order) -> join. Short lanes share a
        row so the box isn't mostly empty (review 8796a8f)."""
        L = self._lay
        x0, x1, gap, cols = L['x0'], L['x1'], L['gap'], L['cols']
        optional = g.get('need') == 'optional'
        col = '#7d8799' if optional else '#5fc3e8'
        top = y
        if prev:
            self._road(c, prev[0], prev[1], x0 + px(40), top, False)
        y += px(10)
        t = c.create_text(x0 + px(12), y, anchor='nw', font=FONT_B, fill=col, width=x1 - x0 - px(24),
                          text=('◌ ' if optional else '⇄ ') + (g.get('title_kr') or '순서 자유')
                               + '  ·  ' + T.group_rule(g))
        y = _bottom(c, t) + px(2)
        if g.get('note_kr'):
            t = c.create_text(x0 + px(12), y, anchor='nw', text=g['note_kr'], fill=COLORS['dim'], font=SMALL,
                              width=x1 - x0 - px(24))
            y = _bottom(c, t)
        y += px(10)
        ix0, ix1 = x0 + px(12), x1 - px(12)
        cwi = (ix1 - ix0 - gap * (cols - 1)) / cols
        info = g.get('lane_info') or []
        used, row_top, row_bottom = 0, y, y
        for i, lane in enumerate(g.get('lanes') or []):
            span = min(len(lane), cols)
            if used and used + span > cols:
                row_top = row_bottom + px(20)
                used, row_bottom = 0, row_top
            lx = ix0 + used * (cwi + gap)
            lw = span * cwi + (span - 1) * gap
            if used:
                c.create_line(lx - gap / 2, row_top, lx - gap / 2, row_top + px(30), fill='#34405a', dash=(3, 3))
            ly = row_top
            li = info[i] if i < len(info) else None
            if li:                                     # recommended order + whether the story needs it (4장 섬)
                story = {'required': ('스토리 필수', COLORS['gold']), 'no': ('스토리엔 불필요', '#8a93a6'),
                         'unconfirmed': ('스토리 필수 미확인', '#f0954a')}.get(li.get('story'), ('', COLORS['dim']))
                r = _chip(c, lx, ly + px(9), f'추천 {i + 1}', '#5fc3e8', FONT_B)
                if story[0]:
                    r = _chip(c, r + px(6), ly + px(9), story[0], story[1])
                ly += px(22)
                if li.get('unlock_kr'):
                    t = c.create_text(lx, ly, anchor='nw', text='🔒 ' + li['unlock_kr'], fill=COLORS['warn'],
                                      font=SMALL, width=lw)
                    ly = _bottom(c, t) + px(2)
                if li.get('note_kr'):
                    t = c.create_text(lx, ly, anchor='nw', text=li['note_kr'], fill=COLORS['dim'], font=SMALL,
                                      width=lw)
                    ly = _bottom(c, t) + px(2)
                ly += px(4)
            lane_steps = [dict(st, _no_num=True) for st in lane]
            b, _p = self._route_rows(c, ly, lane_steps, act, done, None, x0=lx, cw=cwi, cols=span, gap=gap)
            row_bottom = max(row_bottom, b)
            used += span
        y = row_bottom + px(14)
        c.create_text(x0 + px(40) + px(10), y + px(2), anchor='w', text='↓ ' + T.group_join(g), fill=col, font=SMALL)
        y += px(12)
        box = _rrect(c, x0, top, x1, y, px(10), outline=col, width=1, fill='#161c27', dash=(6, 3) if optional else None,
                     tags=('bgbox',))
        c.tag_lower(box)
        return y, (x0 + px(40), y)

    def _act_tip(self, e, r):
        rows = [(r.get('zone_kr', ''), 'gold'), ('할 일: ' + r.get('do_kr', ''), ''),
                ('보상: ' + r.get('reward_kr', ''), 'good')]
        for o in (r.get('choice') or {}).get('options') or []:
            rows.append(('   ◇ ' + o, 'blue'))
        ch = r.get('choice') or {}
        # "can be swapped later" only where the data says so: G3_4 (unclear) and the tattoos (false) said the
        # opposite in the note right below it (review 22e5baa)
        if ch.get('options') and ch.get('changeable') is True:
            rows.append(('받은 뒤에도 패시브 반환 화면(캐릭터 그림 둘레 아이콘)에서 바꿀 수 있어요', 'dim'))
        if r.get('note_kr'):
            rows.append(('※ ' + r['note_kr'], 'dim'))
        conf = T.conf_label(r.get('confidence'))
        if conf:
            rows.append((f'[{conf}]', 'warn'))
        rows.append(('누르면 챙김 ✓ (실제로 받거나 쓴 것만)', 'dim'))
        self.acts.show_tip(e, rows)

    def _draw_act(self, c, W, y, act, done):
        """Acts without route data: the old winding road of reward zones."""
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
        tk.Label(top, text='옵션·이름 찾기:', bg=BG, fg=COLORS['fg'], font=FONT).pack(side='left', padx=(4, 4))
        self.q = tk.StringVar()
        e = tk.Entry(top, textvariable=self.q, width=22, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                     insertbackground=COLORS['fg'], font=FONT)
        e.pack(side='left', ipady=3)
        e.bind('<Return>', lambda _e: self._ins_show('all'))
        button(top, '찾기', lambda: self._ins_show('all')).pack(side='left', padx=4)
        button(top, '시세 다시 계산 (poe.ninja)', self.refresh_prices).pack(side='left', padx=4)
        self.price_info = tk.StringVar(value=f'가격: {T.instill().get("meta", {}).get("fetched", "")} 기준 (저장된 값)')
        tk.Label(top, textvariable=self.price_info, bg=BG, fg=COLORS['dim'], font=SMALL).pack(side='left', padx=6)
        # user 2026-12-28: "전체 다 뜨고, 필요한 옵션 or 캐릭터별 추천": the whole list first, then narrow by an
        # option (chips = common words, matched in the effect text too) or by picks for my character
        from .common import FlowFrame
        self.ins_view, self.ins_limit = 'all', 40
        chips = FlowFrame(f, gap=3)
        chips.pack(fill='x', padx=4, pady=(0, 4))
        self._ins_chips = chips
        self._ins_chip_row()
        self.ins = _Scroll(f, self._draw_instill)
        self.ins.pack(fill='both', expand=True)

    INS_WORDS = ('생명력', '에너지 보호막', '마나', '정신력', '저항', '카오스', '화염', '냉기', '번개', '물리', '주문',
                 '공격', '투사체', '치명타', '회피', '방어도', '막기', '미니언', '이동 속도', '재사용')

    def _ins_chip_row(self):
        row = self._ins_chips
        for w in row.winfo_children():
            w.destroy()
        q = self.q.get().strip()

        def chip(text, on, cmd, fg=None):
            lb = tk.Label(row, text=text, padx=8, pady=2, font=SMALL, cursor='hand2',
                          bg='#4b5263' if on else PANEL, fg=COLORS['gold'] if on else (fg or COLORS['fg']),
                          highlightthickness=1, highlightbackground=COLORS['gold'] if on else LINE)
            lb.pack(side='left')
            lb.bind('<Button-1>', lambda _e: cmd())
        chip(f'전체 {len(T.instill().get("recipes", []))}개', self.ins_view == 'all' and not q,
             lambda: (self.q.set(''), self._ins_show('all')))
        chip('★ 내 캐릭터 추천', self.ins_view == 'mine', lambda: self._ins_show('mine'), fg=COLORS['gold'])
        for w in self.INS_WORDS:
            chip(w, self.ins_view == 'all' and q == w, lambda w=w: (self.q.set(w), self._ins_show('all')))
        row.after_idle(lambda: row._reflow(force=True))

    def _ins_show(self, view):
        self.ins_view, self.ins_limit = view, 40
        self._ins_chip_row()
        self.ins.redraw()
        self.ins.c.yview_moveto(0)

    def _ins_more(self):
        self.ins_limit += 40
        self.ins.redraw()

    def _my_char(self):
        """(class, ascendancy) of the character the coach follows, or (None, None)."""
        b = getattr(self.state, 'build', None)
        cls = getattr(b, 'class_name', '') or ''
        asc = getattr(b, 'ascendancy', '') or ''
        return (cls or None), (asc if asc not in ('', 'None') else None)

    def _ins_cost_key(self, rec):
        src = getattr(self, 'live_from', None)
        lg = getattr(getattr(self.state, 'settings', None), 'league', '') or 'Standard'
        div, _ex = T.recipe_cost(rec, self.live if src and src[0] == lg else None)
        return (div is None, div or 0, rec.get('kr', ''))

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
        more = 0
        if self.ins_view == 'mine':
            recs, title, none_msg = self._ins_picks()
        else:
            found = sorted(T.search(q, limit=100000), key=self._ins_cost_key)     # name, effect text, emotions
            more = max(0, len(found) - self.ins_limit)
            recs = [(r, '') for r in found[:self.ins_limit]]
            title = (f'"{q}" 들어간 조합 {len(found)}개' if q else f'전체 조합 {len(found)}개') + ' · 싼 순'
            none_msg = f'"{q}" 들어간 조합이 없어요 (패시브 이름·효과·감정 이름에서 찾아요)' if q else ''
        c.create_text(px(14), y, anchor='nw', text=title, fill=COLORS['gold'], font=FONT_BIG)
        y += px(36)
        if not recs and none_msg:
            t = c.create_text(px(14), y, anchor='nw', text=none_msg, width=W - px(30), fill=COLORS['dim'], font=FONT)
            y = _bottom(c, t) + px(10)
            if self.ins_view == 'mine':
                cls, asc = self._my_char()
                link = c.create_text(px(14), y, anchor='nw', fill=COLORS['blue'], font=SMALL,
                                     text='🔗 poe.ninja에서 이 전직 빌드들이 쓰는 주입 보기 (브라우저)')
                c.tag_bind(link, '<Button-1>', lambda _e: webbrowser.open(T.ninja_builds_url(asc or cls)))
                y = _bottom(c, link) + px(10)
        for rec, why in recs:
            y = self._recipe_row(c, W, y, rec, why, build, mine) + px(10)
        if more:
            b = c.create_text(W / 2, y + px(6), anchor='n', fill=COLORS['blue'], font=FONT_B,
                              text=f'▼ 40개 더 보기 (남은 {more}개)')
            c.tag_bind(b, '<Button-1>', lambda _e: self._ins_more())
            y = _bottom(c, b) + px(12)
        return y

    def _ins_picks(self):
        """Picks for my character from real usage data only; none -> say so (no guessing from another class)."""
        cls, asc = self._my_char()
        who = asc or cls
        picks = T.picks_for(cls, asc)
        if picks is None:
            from .. import builds_store
            name = builds_store.asc_kr(asc) if asc else (builds_store.CLASS_KR.get(cls, cls) if cls else '')
            return [], '★ 내 캐릭터 추천', (f'{name}: 추천 자료 없음. 이 전직의 사용 통계를 아직 안 넣었어요 '
                                          '(다른 전직 것을 대신 보여주지 않아요). 위 옵션으로 찾아보세요.'
                                          if who else '빌드를 열면 그 캐릭터 추천을 보여줘요.')
        recs = []
        for p in picks['picks']:
            found = T.by_name(p.get('en')) or [dict(p, tree_ids=[])]
            why = f'{T.TIER_KR.get(p.get("tier"), "")} · {p.get("why_kr", "")}'
            if p.get('usage_pct'):
                why += f' (사용 {p["usage_pct"]}%)'
            recs.append((dict(found[0], emotions=p.get('emotions') or found[0].get('emotions')), why))
        return recs, f'★ {picks["title"]}', ''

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
