"""패치노트 탭: 제일 최신 패치를 맨 위 그림 카드로(버전 · 한국어/원문 · 내 빌드 관련 N줄 · 분류 칩), 그 아래 최신 패치
내용(한국어 번역이 있으면 한국어), 그다음 이전 패치에서 내 빌드에 걸린 줄. 출처 poe2db.tw (공식 패치노트를 옮긴 페이지).
인터넷은 "최신 패치노트 받기"를 누를 때만 써요. 게임 화면·클립보드는 읽지 않아요."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import patchnotes as P
from .common import COLORS, FONT, FONT_B, px, FlowFrame, TextBox, button, run_bg

MINE = '내 빌드 (지금 불러온 빌드)'
ALL = '전체 변경'


class PatchPage(ttk.Frame):
    title = '패치노트'
    icon = 'patch'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.notes = []
        self.fetched = None
        self.head = tk.Canvas(self, height=px(122), bg=COLORS['bg'], highlightthickness=0)
        self.head.pack(fill='x')
        self.head.bind('<Configure>', lambda _e: self._draw_head())
        self.section = None                       # chip filter on the newest patch (top-level section, English)
        self._head_info = None
        r = FlowFrame(self)                       # wraps on narrow windows (the filters were pushed off-screen)
        r.pack(fill='x', pady=6)
        button(r, '최신 패치노트 받기 (인터넷)', self.fetch).pack(side='left')
        ttk.Label(r, text='보기:').pack(side='left')
        self.view = tk.StringVar(value=MINE)
        self.view_cb = ttk.Combobox(r, textvariable=self.view, width=30, state='readonly')
        self.view_cb.pack(side='left', padx=4)
        self.view_cb.bind('<<ComboboxSelected>>', lambda _e: self.render())
        ttk.Label(r, text='검색:').pack(side='left')
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=20)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.render())
        button(r, '찾기', self.render).pack(side='left')
        self.fix = tk.BooleanVar(value=True)
        ttk.Checkbutton(r, text='버그 수정도 보기', variable=self.fix, command=self.render).pack(side='left', padx=8)
        self.show_en = tk.BooleanVar(value=False)
        ttk.Checkbutton(r, text='원문(영어)도 보기', variable=self.show_en, command=self.render).pack(side='left')
        self.links = ttk.Frame(self)
        self.links.pack(fill='x')
        self.info = tk.StringVar(value='')
        ttk.Label(self, textvariable=self.info, foreground='#8a8a8a').pack(anchor='w')
        self.out = TextBox(self, height=30)
        self.out.pack(fill='both', expand=True)
        self.after(600, self.load_cache)
        state.on_build(self.render)

    # ------------------------------------------------------------------ data
    def load_cache(self):
        try:
            self.notes, self.fetched = P.cached()
        except Exception:
            self.notes, self.fetched = [], None
        self._fill_views()
        self.render()

    def fetch(self):
        def done(notes):
            self.notes, self.fetched = notes, time.time()
            self._fill_views()
            self.render()

        def fail(msg):
            self.info.set(f'패치노트를 받지 못했어요: {msg}')
        run_bg(self, P.fetch, done, fail=fail, state=self.state, busy='poe2db에서 패치노트 받는 중...')

    def _raw_classes(self):
        try:
            return self.state.get_tree().raw_classes
        except Exception:
            return []

    def _fill_views(self):
        views = [MINE, ALL]
        for c in self._raw_classes():
            name = c.get('name')
            if not name:
                continue
            views.append(f'직업: {name}')
            for a in c.get('ascendancies', []) or []:
                if a and a.get('name'):
                    views.append(f'전직: {name} · {a["name"]}')
        self.view_cb['values'] = views

    def _terms(self):
        v = self.view.get()
        if v == MINE:
            b = self.state.build
            if not b:
                return None
            try:
                tree = self.state.get_tree()
            except Exception:
                tree = None
            return P.build_terms(b, tree)
        if v.startswith('직업: '):
            return P.class_terms(v[4:], None, self._raw_classes())
        if v.startswith('전직: '):
            cls, asc = v[4:].split(' · ', 1)
            return P.class_terms(cls, asc, self._raw_classes())
        return []

    # ------------------------------------------------------------------ view
    def render(self):
        o = self.out
        o.clear()
        for w in self.links.winfo_children():
            w.destroy()
        if not self.notes:
            o.line('아직 받은 패치노트가 없어요. "최신 패치노트 받기"를 눌러 주세요.', 'dim')
            self.info.set('')
            self._head_info = None
            self._draw_head()
            return
        versions = P.ordered_versions(self.notes)
        latest = versions[0]
        when = time.strftime('%m/%d %H:%M', time.localtime(self.fetched)) if self.fetched else '?'
        self.info.set(f'받은 버전: {", ".join(versions)} (받은 시각 {when}) · 분류(버그 수정/수치 변경)는 자동이라 틀릴 수 있어요')
        seen = set()
        for n in self.notes:
            if n.url and n.url not in seen:
                seen.add(n.url)
                button(self.links, f'{n.version} 원문 열기', lambda u=n.url: webbrowser.open(u)).pack(side='left', padx=2)
        notes = [n for n in self.notes if self.fix.get() or n.kind != '버그 수정']
        q = self.q.get().strip().lower()
        if q:
            notes = [n for n in notes if q in f'{n.section} {n.parent} {n.text} {n.section_ko} {n.text_ko or ""}'.lower()]
        terms = self._terms()
        no_build = terms is None
        terms = terms or []
        for n in self.notes:
            n.hits = []
        hit = P.match(notes, terms) if terms else []
        b = self.state.build
        mine = b.ascendancy if (b and self.view.get() == MINE) else ''
        every = P.all_ascendancies(self._raw_classes())
        main = [n for n in hit if not P.other_ascendancy(n, mine, every)]
        other = [n for n in hit if P.other_ascendancy(n, mine, every)]
        new_all = [n for n in notes if n.version == latest]
        new_hits = [n for n in main if n.version == latest]
        filtered = bool(q) or not self.fix.get()
        unfiltered = 0
        if terms and filtered:
            # review ec8bcf7: 0 lines under a search / without bug fixes is not "this patch didn't touch my build"
            # (match only sets .hits on lines it hits, with the same terms: shown lines keep the same marks)
            every_new = [n for n in self.notes if n.version == latest]
            unfiltered = len([n for n in P.match(every_new, terms) if not P.other_ascendancy(n, mine, every)])
        old_hits = [n for n in main if n.version != latest]
        self._head_info = {'version': latest, 'ko': P.has_korean(latest), 'total': len(new_all),
                           'hits': len(new_hits), 'terms': bool(terms), 'no_build': no_build,
                           'filtered': filtered, 'unfiltered': unfiltered,
                           'view': self.view.get(), 'sections': _sections(new_all)}
        self._draw_head()

        title = '내 빌드' if self.view.get() == MINE else self.view.get()
        if no_build:
            o.line('빌드 탭에서 빌드를 불러오면 내 빌드에 걸린 줄을 골라 줘요.', 'warn')
        if terms:
            o.line(f'{latest} · {title} 관련 {len(new_hits)}줄', 'big', 'gold')
            if new_hits:
                self._list(new_hits, None)
            else:
                o.line('  이번 패치에서 이 빌드가 쓰는 이름(스킬·발동 스킬·보조 젬·고유·전직·찍은 노드)이 나온 줄이 없어요.', 'dim')
            o.line()
        shown = [n for n in new_all if self.section is None or _top(n) == self.section]
        head = f'{latest} 전체 {len(shown)}줄' + (f' · {_top_ko(shown[0])}만' if self.section and shown else '')
        self._list(shown, head, limit=400)
        if terms and old_hits:
            o.line()
            o.line(f'이전 패치에서 {title} 관련 {len(old_hits)}줄', 'big', 'gold')
            self._list(old_hits, None, limit=200)
        if other:
            o.line()
            o.line(f'다른 전직 항목에 나온 같은 이름 {len(other)}줄 (보통 내 빌드와 상관없어요)', 'bold')
            self._list(other, None, dim=True)
        if terms:
            o.line()
            o.line(f'찾은 이름 {len(terms)}개: ' + ', '.join(t[2] for t in terms[:40])
                   + (' ...' if len(terms) > 40 else ''), 'dim')

    def _draw_head(self):
        """Newest patch as a card: version, language, my-build count, section chips (click = only that section)."""
        c = self.head
        c.delete('all')
        info = self._head_info
        W = max(c.winfo_width(), px(600))
        if not info:
            return
        gold, good, dim, fg = COLORS['gold'], COLORS['good'], COLORS['dim'], COLORS['fg']
        pad = px(8)
        c.create_rectangle(1, 1, W - 2, px(118), fill=COLORS['panel'], outline=COLORS['line'])
        # version block
        c.create_text(pad + px(6), px(22), anchor='w', text='최신 패치', fill=dim, font=FONT)
        c.create_text(pad + px(6), px(54), anchor='w', text=info['version'], fill=gold,
                      font=(FONT[0], FONT[1] + 12, 'bold'))
        c.create_text(pad + px(6), px(86), anchor='w', text=f'{info["total"]}줄', fill=dim, font=FONT)
        x = px(150)
        # language chip
        if info['ko']:
            _pill(c, x, px(22), '한국어 · 코치 번역 (비공식)', good)
        else:
            _pill(c, x, px(22), '아직 번역 없음 · 원문(영어)', dim)
        # my build block
        if info['terms']:
            n = info['hits']
            who = '내 빌드' if info['view'] == MINE else info['view']
            if n:
                col, mark, big, sub = gold, '!', f'{who} 관련 {n}줄', '아래 맨 위에 모아 뒀어요'
            elif info.get('filtered'):
                # a search / hidden bug fixes made it 0: say so, with the count without filters (review ec8bcf7)
                col, mark = dim, '–'
                big = '지금 필터에서 관련 줄 없음'
                sub = (f'필터 없이 보면 {who} 관련 {info["unfiltered"]}줄' if info.get('unfiltered')
                       else f'필터 없이도 {who}가 쓰는 이름이 나온 줄은 없어요')
            else:
                # no name match is not proof of no effect (general changes can still matter): neutral mark
                col, mark, big = dim, '0', f'{who} 이름이 나온 줄 없음'
                sub = '스킬·젬·고유·전직·노드 이름 기준이에요. 일반 변경은 직접 훑어보세요'
            c.create_oval(x, px(42), x + px(40), px(82), outline=col, width=2)
            c.create_text(x + px(20), px(62), text=mark, fill=col, font=(FONT[0], FONT[1] + 6, 'bold'))
            c.create_text(x + px(50), px(54), anchor='w', text=big, fill=col, font=(FONT[0], FONT[1] + 5, 'bold'))
            c.create_text(x + px(50), px(76), anchor='w', text=sub, fill=dim, font=FONT)
        elif info['no_build']:
            c.create_text(x, px(62), anchor='w', text='빌드를 불러오면 내 빌드 관련 줄을 세어 줘요', fill=dim,
                          font=FONT_B)
        # section chips
        cx = x
        y = px(102)
        for sec, ko, cnt in info['sections'][:8]:
            on = self.section == sec
            col = gold if on else ('#8fa0b8' if self.section is None else '#5d6a80')
            r = _pill(c, cx, y, f'{ko} {cnt}', col, tag=f'sec:{sec}')
            c.tag_bind(f'sec:{sec}', '<Button-1>', lambda _e, s=sec: self._pick_section(s))
            c.tag_bind(f'sec:{sec}', '<Enter>', lambda _e: c.config(cursor='hand2'))
            c.tag_bind(f'sec:{sec}', '<Leave>', lambda _e: c.config(cursor=''))
            cx = r + px(6)
            if cx > W - px(120):
                break

    def _pick_section(self, sec):
        self.section = None if self.section == sec else sec
        self.render()

    def _list(self, notes, header, limit=None, dim=False):
        o = self.out
        if header:
            o.line(header, 'big', 'gold')
        last = None
        for n in notes[:limit] if limit else notes:
            head = f'{n.version} · {n.section_ko}'
            if head != last:
                o.line()
                o.line(head, 'bold')
                last = head
            tag = '[버그 수정]' if n.kind == '버그 수정' else ('[수치 변경]' if n.kind == '수치 변경' else '[변경]')
            who = ' · '.join(f'{t[0]} {t[2]}' for t in n.hits)
            o.write(f'  {tag} ', 'dim' if dim or n.kind == '버그 수정' else 'warn')
            if who:
                o.write(f'({who}) ', 'gold' if not dim else 'dim')
            parent = n.parent_ko or n.parent
            if parent:
                o.write(parent[:120] + ' → ', 'dim')
            ko = n.text_ko
            o.line(ko or n.text, 'dim' if dim else ())
            if ko and self.show_en.get():
                o.line(f'      {n.text}', 'dim')
        if limit and len(notes) > limit:
            o.line(f'... {len(notes) - limit}줄 더 (검색으로 좁혀 보세요)', 'dim')


def _top(n):
    return n.section.split(' · ')[0].strip()


def _top_ko(n):
    t = _top(n)
    return P.ko_line(n.version, t) or P.SECTION_KO.get(t.lower(), t)


def _sections(notes):
    """[(english top section, korean label, count)] in page order."""
    out = {}
    for n in notes:
        t = _top(n)
        if t not in out:
            out[t] = [_top_ko(n), 0]
        out[t][1] += 1
    return [(k, v[0], v[1]) for k, v in out.items()]


def _pill(c, x, y, text, col, tag=None):
    t = c.create_text(x + px(9), y, anchor='w', text=text, fill=col, font=FONT, tags=(tag,) if tag else ())
    bb = c.bbox(t)
    r = c.create_rectangle(x, bb[1] - px(3), bb[2] + px(9), bb[3] + px(3), fill=COLORS['bg'], outline=col,
                           tags=(tag,) if tag else ())
    c.tag_raise(t, r)
    return bb[2] + px(9)
