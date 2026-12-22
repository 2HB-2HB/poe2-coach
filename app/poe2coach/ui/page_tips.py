"""팁 탭: 막별 꼭 챙길 영구 보상, 전직 포인트, 목걸이 주입(환영 액체 감정) 조합, 각종 팁.

자료는 앱에 들어 있는 data/tips.json, data/instill.json (2026-12-22 기준). 인터넷은 "시세 다시 계산"을 누를 때만
poe.ninja에 써요. 게임 화면·클립보드는 읽지 않아요."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import tips as T
from .common import px, FlowFrame, TextBox, button, run_bg


class _Box(TextBox):
    """TextBox with clickable source links."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self._n = 0
        self.text.tag_configure('link', foreground='#6fa8dc', underline=True)

    def link(self, label, url):
        if not url:
            return
        self._n += 1
        tag = f'url{self._n}'
        self.write(label, 'link', tag)
        self.text.tag_bind(tag, '<Button-1>', lambda _e, u=url: webbrowser.open(u))
        self.text.tag_bind(tag, '<Enter>', lambda _e: self.text.configure(cursor='hand2'))
        self.text.tag_bind(tag, '<Leave>', lambda _e: self.text.configure(cursor=''))

    def sources(self, keys):
        keys = list(dict.fromkeys(k for k in keys or [] if T.source_url(k).startswith('http')))
        if not keys:
            return
        self.write('   출처: ', 'dim')
        for i, k in enumerate(keys):
            if i:
                self.write(' · ', 'dim')
            self.link(T.source_label(k), T.source_url(k))
        self.write('\n')


class TipsPage(ttk.Frame):
    title = '팁'
    icon = 'check'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.live = None              # {english emotion name: divine, '_ex_per_div': n} after "시세 다시 계산"
        ttk.Label(self, text='막별로 꼭 챙길 영구 보상, 전직 포인트, 목걸이 주입 조합, 알아 두면 좋은 팁을 모았어요. '
                             '"확인 필요"는 자료가 하나뿐이라 게임에서 한 번 더 봐야 하는 내용이에요.',
                  wraplength=px(1000)).pack(anchor='w')
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill='both', expand=True, pady=(6, 0))
        self._build_rewards()
        self._build_ascend()
        self._build_instill()
        self._build_tips()
        state.on_build(lambda *_a: self.render_instill())

    # ------------------------------------------------------------------ 막별 보상
    def _build_rewards(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text='막별 꼭 챙길 보상')
        o = _Box(f, height=30)
        o.pack(fill='both', expand=True)
        cr = T.tips().get('campaign_rewards', {})
        tot = cr.get('totals') or {}
        if tot:
            res = tot.get('res') or {}
            o.line('캠페인 영구 보상 합계', 'gold', 'big')
            o.line(f'무기 세트 패시브 포인트 {tot.get("weapon_set_passive", "?")} · 정신력 {tot.get("spirit", "?")} · '
                   f'화염/냉기/번개 저항 각 {res.get("fire", "?")}% · 생명력 +{tot.get("life_flat", "?")}, '
                   f'{tot.get("life_pct", "?")}% · 마나 {tot.get("mana_pct", "?")}% · 호신부 슬롯 {tot.get("charm_slots", "?")}')
            if tot.get('note_kr'):
                o.line(tot['note_kr'], 'dim')
            o.line()
        for act in cr.get('acts', []):
            o.line(act.get('title') or f'{act.get("act")}장', 'gold', 'big')
            for r in act.get('rewards', []):
                o.write(f'• {r.get("zone_kr", "")}', 'bold')
                o.write(f' — {r.get("do_kr", "")}\n')
                o.write('   → ', 'dim')
                o.write(r.get('reward_kr', ''), 'good')
                c = T.conf_label(r.get('confidence'))
                if c:
                    o.write(f'  [{c}]', 'warn')
                o.write('\n')
                for opt in (r.get('choice') or {}).get('options') or []:
                    o.line(f'      ◇ {opt}', 'blue')
                if r.get('note_kr'):
                    o.line(f'   ※ {r["note_kr"]}', 'dim')
                o.sources(r.get('sources'))
            o.line()

    # ------------------------------------------------------------------ 전직 / 엔드게임 영구 보상
    def _build_ascend(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text='전직 포인트 · 엔드게임 보상')
        o = _Box(f, height=30)
        o.pack(fill='both', expand=True)
        o.line('전직 포인트 8점 모으기', 'gold', 'big')
        for a in T.tips().get('ascendancy_points', []):
            o.write(f'• {a.get("points")}점', 'bold')
            o.write(f'  (레벨 {a.get("level")} 즈음)  ', 'dim')
            o.write(a.get('how_kr', ''))
            c = T.conf_label(a.get('confidence'))
            o.line(f'  [{c}]' if c else '', 'warn')
        o.line()
        o.line('엔드게임 탐험 영구 보상', 'gold', 'big')
        for b in T.tips().get('endgame_permanent', []):
            o.write(f'• {b.get("kr")}', 'bold')
            o.line(f'  {b.get("effect_kr", "")}', 'good')
        o.sources(['db_boon'])

    # ------------------------------------------------------------------ 목걸이 주입
    def _build_instill(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text='목걸이 주입 (액체 감정)')
        ttk.Label(f, text='엔드게임에서 열려요(이상한 투영 퀘스트 → 환영 지도 보스 5번 → 시든 버드나무). 감정 3개는 '
                          '넣는 순서가 중요해요. 트리에서 이미 찍은 패시브는 주입해도 효과가 없어요.',
                  wraplength=px(1000)).pack(anchor='w')
        r = FlowFrame(f)
        r.pack(fill='x', pady=4)
        ttk.Label(r, text='찾기 (패시브·효과·감정 이름):').pack(side='left')
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=24)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.render_instill())
        button(r, '찾기', self.render_instill).pack(side='left')
        button(r, '시세 다시 계산 (poe.ninja)', self.refresh_prices).pack(side='left', padx=8)
        self.price_info = tk.StringVar(value=f'가격: {T.instill().get("meta", {}).get("fetched", "")} 기준 (저장된 값)')
        ttk.Label(r, textvariable=self.price_info, foreground='#8a8a8a').pack(side='left')
        self.io = _Box(f, height=26)
        self.io.pack(fill='both', expand=True)
        self.after(300, self.render_instill)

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
        div, ex = T.recipe_cost(rec, self.live)
        if div is None:
            return '가격 없음'
        if ex is not None and div < 1:
            return f'약 {ex:,.0f} 엑잘'
        return f'약 {div:.2f} 디바인'

    def _recipe(self, rec, build, mine, why=''):
        o = self.io
        o.write(f'• {rec.get("kr")}', 'bold')
        o.write(f'   {self._cost(rec)}', 'gold')
        if rec.get('anoint_only'):
            o.write('  (주입 전용)', 'blue')
        o.write('\n')
        o.line('   순서: ' + ' → '.join(f'{i + 1}. {T.emotion_kr(e)}' for i, e in enumerate(rec.get('emotions') or [])))
        lines = T.effect_lines(rec)
        for line in lines:
            o.line(f'   {line}', 'good')
        if not lines:
            o.line('   효과: 한국어 설명이 없어요 (게임에서 확인)', 'dim')
        if why:
            o.line(f'   {why}', 'dim')
        note = T.taken_note(rec, build, mine)
        if note:
            o.line(f'   ⚠ {note}', 'warn')

    def render_instill(self):
        if not hasattr(self, 'io'):
            return
        o = self.io
        o.clear()
        build, mine = self._nodes()
        q = self.q.get().strip()
        if not q:
            o.line('얼음 사격 데드아이 추천 (poe.ninja 사용 비율 기준)', 'gold', 'big')
            for p in T.instill().get('deadeye_ice_shot_picks', []):
                recs = T.by_name(p.get('en')) or [dict(p, tree_ids=[])]
                why = f'[{T.TIER_KR.get(p.get("tier"), p.get("tier", ""))}] {p.get("why_kr", "")}'
                if p.get('usage_pct'):
                    why += f' (사용 {p["usage_pct"]}%)'
                self._recipe(dict(recs[0], emotions=p.get('emotions') or recs[0].get('emotions')), build, mine, why)
            o.write('\n')
            o.sources(['ninja', 'poe2db_le', 'cc_an', 'ol_an'])
            o.line()
            o.line(f'전체 조합 {len(T.instill().get("recipes", []))}개: 위 칸에 패시브 이름이나 효과(예: 냉기, 회피)를 '
                   '넣고 찾기를 눌러요.', 'dim')
            return
        found = T.search(q)
        o.line(f'"{q}" 찾은 조합 {len(found)}개' + (' (60개까지만 보여요)' if len(found) >= 60 else ''), 'gold', 'big')
        for rec in found:
            self._recipe(rec, build, mine)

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

        def done(p):
            self.live = p
            self.price_info.set('가격: 방금 poe.ninja에서 받은 시세')
            self.render_instill()

        def fail(msg):
            self.price_info.set(f'시세를 못 받았어요 (저장된 값 사용): {msg}')
        run_bg(self, work, done, fail=fail, state=self.state, busy='poe.ninja에서 액체 감정 시세 받는 중...')

    # ------------------------------------------------------------------ 팁
    def _build_tips(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text='각종 팁')
        r = FlowFrame(f)
        r.pack(fill='x', pady=(0, 4))
        ttk.Label(r, text='찾기:').pack(side='left')
        self.tq = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.tq, width=24)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.render_tips())
        button(r, '찾기', self.render_tips).pack(side='left')
        self.to = _Box(f, height=30)
        self.to.pack(fill='both', expand=True)
        self.after(300, self.render_tips)

    def render_tips(self):
        o = self.to
        o.clear()
        q = self.tq.get().strip().casefold()
        cat = None
        all_tips = T.tips().get('tips', [])
        order = list(dict.fromkeys(t.get('category') for t in all_tips))
        for t in sorted(all_tips, key=lambda t: order.index(t.get('category'))):
            if q and q not in (t.get('title_kr', '') + ' ' + t.get('body_kr', '') + ' ' + t.get('category', '')).casefold():
                continue
            if t.get('category') != cat:
                cat = t.get('category')
                o.line()
                o.line(cat or '', 'gold', 'big')
            o.write(f'• {t.get("title_kr", "")}', 'bold')
            o.write(f'  ({T.STAGE_KR.get(t.get("stage"), "")})', 'dim')
            c = T.conf_label(t.get('confidence'))
            if c == '확인 필요':
                o.write(f'  [{c}]', 'warn')
            o.write('\n')
            o.line(f'   {t.get("body_kr", "")}')
            o.sources(t.get('sources'))
