"""경로석 탭: F7로 복사한 경로석의 위험 신호등 + 맵 기록으로 그린 티어 사다리 (안정 ★ / 도전 ▲).

그림 먼저 (user 2026-12-22 "텍스트보다 이미지 도식화"): 신호등 · 티어 돌 · 위험 칩, 긴 설명은 마우스를 올리면 나와요.
화면은 읽지 않아요. 경로석 글은 F7(복사 한 번) 또는 "붙여넣기" 버튼(누를 때 클립보드 한 번)으로만 들어와요."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import waystone as W
from .common import COLORS, FONT, FONT_B, px, button
from .page_tips import _Scroll, _wrap, _bottom, _chip

BG = COLORS['bg']
PANEL = COLORS['panel']
SMALL = (FONT[0], FONT[1] - 1)
LIGHT = {'go': COLORS['good'], 'care': COLORS['warn'], 'stop': COLORS['bad'], 'check': COLORS['dim']}
SEV_COL = {3: COLORS['bad'], 2: '#f09a4a', 1: COLORS['warn']}


class WaystonePage(ttk.Frame):
    title = '경로석'
    icon = 'decision'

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
        self.res = (W.check(self.text, first_boss=self.first.get(), build_fit=W.build_fit(self.state.build_xml))
                    if self.text else None)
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
        y = px(8)
        y = self._draw_check(c, w, y) + px(22)
        y = self._draw_ladder(c, w, y) + px(16)
        return y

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
            label = f'{mark} {h["short"]} {"●" * h["sev"]}'
            tw = len(label) * px(9) + px(24)
            if x + tw > w - px(12):
                x, y = px(12), y + px(30)
            tag = f'h{id(h)}'
            right = _chip(c, x, y + px(10), label, col)
            c.addtag_overlapping(tag, x, y, right, y + px(20))
            rows = [(h['short'], 'gold'), (h['line'], 'body'),
                    (('죽을 위험' if h['cat'] == 'survival' else '클리어가 느려짐') + f' · 위험도 {h["sev"]}', 'dim')]
            if h.get('note'):
                rows.append((h['note'], 'dim'))
            c.tag_bind(tag, '<Enter>', lambda e, rows=rows: self.view.show_tip(e, rows))
            c.tag_bind(tag, '<Motion>', lambda e, rows=rows: self.view.show_tip(e, rows))
            x = right + px(8)
        y += px(34)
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
        _wrap(c, px(12), y + px(2), W.BASIS + '. 점수 기준선과 6속성 부활 0번은 연구 정리값이에요 (게임 숫자 확인 전). '
              '실제 저항·생존력은 안 봐요.', w - px(24), SMALL, COLORS['dim'], 'nw', 'left')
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
            (f'{dots} {W.VERDICT_KR[v]}', W.VERDICT_STYLE[v]), (W.BASIS, 'dim'), ('sep', 'sep')]
    surv = [h for h in res['hits'] if h['cat'] == 'survival']
    clear = [h for h in res['hits'] if h['cat'] == 'clear']
    if surv:
        rows.append(('☠ ' + ' · '.join(f'{h["short"]}{"●" * h["sev"]}' for h in sorted(surv, key=lambda h: -h['sev'])),
                     'bad' if res['survival'] >= 5 else 'warn'))
    if clear:
        rows.append(('⏳ ' + ' · '.join(h['short'] for h in clear) + (' → 수익용 비추' if res['clear_warn'] else ''), 'dim'))
    if not res['hits'] and not res.get('unknown') and res['lines']:
        rows.append(('알아본 옵션 중 위험한 것 없음', 'good'))
    for n in res['notes']:
        rows.append((n, 'warn'))
    if sp and sp.get('stable'):
        rows.append((f'내 기록: ★ 안정 {sp["stable"]}T{" (임시)" if sp["provisional"] else ""} · ▲ 도전 {sp["push"]}T', 'gold'))
    return rows
