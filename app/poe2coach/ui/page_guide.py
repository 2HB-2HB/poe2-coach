"""레벨 가이드 탭: 가이드 팁을 지금 캐릭터 레벨에 맞춰 보여주기 (+ PoB 빌드 안 작성자 메모)."""
from __future__ import annotations

import re
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, simpledialog, filedialog

from .. import datastore, guides
from ..guides import Tip
from ..build.pob_code import SLOT_KO
from .gem_board import ko
from .common import TextBox, button, FONT_B, FlowFrame, COLORS
from .guide_cards import Timeline, Cards, done_slot, load_done, save_done, tip_key, short_stage

KIND_TAG = {'젬': 'blue', '장비': 'gold', '패시브': 'good', '퀘스트': 'warn'}


class GuidePage(ttk.Frame):
    title = '레벨 가이드'
    icon = 'guide'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.all = []
        top = FlowFrame(self)
        top.pack(fill='x')
        ttk.Label(top, text='가이드:').pack(side='left')
        self.pick = ttk.Combobox(top, width=40, state='readonly')
        self.pick.pack(side='left', padx=4)
        self.pick.bind('<<ComboboxSelected>>', lambda _e: self.show())
        ttk.Label(top, text='볼 레벨').pack(side='left', padx=(14, 2))
        self.level = tk.IntVar(value=1)
        sp = ttk.Spinbox(top, from_=1, to=100, width=5, textvariable=self.level, command=self.show)
        sp.pack(side='left')
        sp.bind('<Return>', lambda _e: self.show())
        button(top, '빌드 레벨로', self.from_build).pack(side='left', padx=4)
        button(top, '원문 열기', self.open_url).pack(side='left', padx=4)
        button(top, '내 가이드 만들기(붙여넣기)', self.make_own).pack(side='right')
        button(top, '가이드 파일 불러오기', self.import_file).pack(side='right', padx=4)
        self.head = ttk.Label(self, text='', font=FONT_B, foreground=COLORS['gold'])
        self.head.pack(anchor='w', pady=(6, 0))
        self.timeline = Timeline(self, self._pick_level)
        self.timeline.pack(fill='x', pady=(2, 2))
        self.cards = Cards(self, self._toggle_done)
        self.cards.pack(fill='both', expand=True, pady=(2, 6))
        self.done = set()
        self.camp_keys = set()
        self.notes_lbl = button(self, '작성자 메모 (PoB 빌드 안) ▸', self.toggle_notes)
        self.notes = TextBox(self, height=9)          # folded; the button shows only when the build has notes
        state.on_build(self.on_build)
        self.reload()
        self.on_build()

    def reload(self, select=None):
        self.all = list(self.state.extra_guides) + guides.load_all()
        self.pick['values'] = [g.title + ('' if g.builtin else ' (내 가이드)') for g in self.all]
        if self.all:
            idx = next((i for i, g in enumerate(self.all) if g.id == select), 0)
            self.pick.current(idx)
        self.show()

    def guide(self):
        i = self.pick.current()
        return self.all[i] if 0 <= i < len(self.all) else None

    def on_build(self):
        cur = self.guide()
        if [g.id for g in self.all[:len(self.state.extra_guides)]] != [g.id for g in self.state.extra_guides]:
            self.reload(select=self.state.extra_guides[0].id if self.state.extra_guides else (cur.id if cur else None))
        b = self.state.build
        if self.state.settings.char_level:
            self.level.set(self.state.settings.char_level)      # the real character level beats the stage level
        elif b:
            self.level.set(b.level)
        text = guides.pob_notes(self.state.build_xml) if self.state.build_xml else ''
        self.notes.set(text or '')
        if text and not self.notes_lbl.winfo_manager():
            self.notes_lbl.pack(anchor='w')
        elif not text:
            self.notes_lbl.pack_forget()
            self.notes.pack_forget()
        self.show()

    def toggle_notes(self):
        if self.notes.winfo_manager():
            self.notes.pack_forget()
            self.notes_lbl.configure(text='작성자 메모 (PoB 빌드 안) ▸')
        else:
            self.notes.pack(fill='both', expand=False, after=self.notes_lbl)
            self.notes_lbl.configure(text='작성자 메모 (PoB 빌드 안) ▾')

    def from_build(self):
        if self.state.build:
            self.level.set(self.state.build.level)
            self.show()

    def open_url(self):
        g = self.guide()
        if g and g.url:
            webbrowser.open(g.url)

    def _pick_level(self, lv):
        self.level.set(lv)
        self.show()

    def _toggle_done(self, tip):
        k = tip_key(tip)
        if k in self.camp_keys:                       # zone guide checks: kept per character, not per guide
            done = load_done(self._camp_slot())
            done.symmetric_difference_update({k})
            save_done(self._camp_slot(), done)
            self.show(keep_scroll=True)
            return
        g = self.guide()
        if not g:
            return
        self.done.symmetric_difference_update({k})
        save_done(self._slot(g), self.done)
        self.show(keep_scroll=True)

    def _camp_slot(self):
        from .. import builds_store
        cur = builds_store.current()
        return done_slot('campaign', cur['id'] if cur else '')

    def _zone_sections(self):
        """Cards for the zone the game log says I'm in: bosses, permanent rewards (꼭 챙기기), next zones, and the
        act's rewards still not ticked. Empty when the log is off or I'm in a map / hideout."""
        from .. import campaign
        self.camp_keys = set()
        aid = getattr(self.state, 'zone', '') or ''
        z = campaign.zone(aid)
        if not z:
            return [], set()
        done = load_done(self._camp_slot())
        act = campaign.act_label(z)
        lv = getattr(self.state, 'zone_level', 0) or z.get('level', 0)
        title = f'지금 지역: {z["kr"]} ({act}' + (f' · 지역 레벨 {lv}' if lv else '') + ') · 게임 로그 기준'
        here = []
        for b in z.get('bosses_kr') or z.get('bosses_en') or []:
            here.append(Tip(1, 100, '퀘스트', f'보스: {b}', when='이 지역'))
        for r in campaign.key_rewards(z):
            here.append(Tip(1, 100, '패시브', f'{z["kr"]}: {campaign.reward_line(r)}',
                            when=f'꼭 챙기기 · {campaign.KIND_KR.get(r["kind"], "")}'))
        picks = [r for r in z.get('rewards', []) if r.get('kind') == 'other']
        if picks:
            src = picks[0].get('from_kr') or picks[0].get('from_en', '')
            here.append(Tip(1, 100, '퀘스트', f'{src}: 영구 보상 중 하나 고르기 — ' +
                            ' / '.join(r.get('kr') or r['en'] for r in picks), when='이 지역'))
        if z.get('town') and not here:
            here.append(Tip(1, 100, '퀘스트', f'{z["kr"]}: 마을이에요. 상점·퀘스트 보상 확인', when='이 지역'))
        nxt = z.get('next_kr') or []
        sections = [(title, COLORS['gold'], here, False)] if here else \
            [(title, COLORS['gold'], '이 지역엔 보스나 영구 보상이 없어요.', False)]
        if nxt:
            sections.append(('', COLORS['dim'], '연결된 곳: ' + ' · '.join(nxt), False))
        left = []
        for k, a, r in campaign.act_rewards(z):
            if k == aid:
                continue
            left.append(Tip(1, 100, '패시브', f'{a["kr"]}: {campaign.reward_line(r)}',
                            when=f'{act} 영구 보상 · {campaign.KIND_KR.get(r["kind"], "")}'))
        self.camp_keys = {tip_key(t) for t in here + left}
        rest = [t for t in left if tip_key(t) not in done]
        if rest:
            sections.append((f'{act}에서 아직 안 챙긴 영구 보상', COLORS['good'], rest, False))
        qs = campaign.required_quests(z)
        if qs:
            sections.append(('', COLORS['dim'], f'{act} 필수 퀘스트: ' + ' → '.join(qs), False))
        got = [t for t in here + left if tip_key(t) in done]
        if got:
            sections.append((f'{act} 챙긴 것', COLORS['good'], got, True))
        return sections, done

    def _slot(self, g):
        from .. import builds_store
        cur = builds_store.current()
        return done_slot(g.id, cur['id'] if cur else '')

    def _real(self):
        return self.state.settings.char_level or None

    def _stages(self):
        """[(lo, hi, short label)] of the build's stages (from the build tab), for the timeline."""
        bp = self.state.app.pages.get('빌드') if getattr(self.state, 'app', None) else None
        if bp is None or not getattr(bp, 'stage_rows', None) or len(bp.stage_rows) < 2:
            return []
        try:
            ranges = bp.stage_ranges()
        except Exception:                                   # noqa: BLE001
            return []
        titles = short_stage([t for _i, t in bp.stage_rows])
        out = []
        for r, t in zip(ranges, titles):
            if r:
                out.append((r[0], min(r[1], 100), re.sub(r'^\d+\.\s*', '', t)))
        return out

    def _delta_cards(self):
        """Guide build stages: what changes from the stage before, as picture cards (UI review + user ask)."""
        d = getattr(self.state, 'stage_delta', None)
        if not d:
            return None, []
        a, b = short_stage([d['from'], d['to']])
        cards = []
        if d['gems_in']:
            cards.append(Tip(1, 100, '젬', '새 젬: ' + ', '.join(ko(x) for x in d['gems_in']), '',
                             tuple(d['gems_in'])))
        if d['gems_out']:
            cards.append(Tip(1, 100, '젬', '빼는 젬: ' + ', '.join(ko(x) for x in d['gems_out']), '',
                             tuple(d['gems_out'])))
        for slot, old, new, text in d['gear']:
            cards.append(Tip(1, 100, '장비', f'{SLOT_KO.get(slot, slot)}: {old or "(없음)"} → {new or "(뺌)"}',
                             '', (), text))
        if d['points']:
            cards.append(Tip(1, 100, '패시브', f'참고 빌드 패시브 {d["points"]:+d}점 차이 (패시브 트리 탭에서 길 확인)'))
        # short header, folded by default (review 1c5af3c); the count is added by the card list
        return f'빌드 단계 {a} → {b} 바뀌는 것 · 빌드 파일 비교, 내 장착 아님', cards

    def show(self, keep_scroll=False):
        g = self.guide()
        try:
            lv = int(self.level.get())
        except (tk.TclError, ValueError):
            lv = 1
        stages = self._stages()
        dtitle, dcards = self._delta_cards()
        if not g:
            self.head.configure(text='불러온 가이드가 없어요. "가이드 파일 불러오기"나 "내 가이드 만들기"로 넣을 수 있어요.')
            self.timeline.set(lv, stages, [], self._real())
            zsec, zdone = self._zone_sections()
            self.cards.set(zsec + ([(dtitle, COLORS['gold'], dcards, False)] if dcards else []), zdone)
            return
        self.done = load_done(self._slot(g))
        src = ' · '.join(x for x in (g.author, f'게임 {g.game_version} 기준' if g.game_version else '') if x)
        real = self._real()
        who = (f'내 캐릭터 레벨 {real}' if real else '내 캐릭터 레벨 미등록 (F6 또는 빌드 탭에서 등록)') + \
            ('' if real == lv else f' · 레벨 {lv} 미리보기')
        from .. import builds_store
        if builds_store.current() is None:
            who += ' · 저장 안 된 빌드라 ✔ 기록은 캐릭터 구분 없이 이 가이드 공통'
        self.head.configure(text=g.title + (f'   ({src})' if src else '') + '\n' + who)
        if not any(g is x for x in self.state.extra_guides):
            stages = []                                   # the build's stage band belongs to the build's own guide
        marks = [(t.min, {'젬': '#7fb8ff', '장비': '#e8b64c'}.get(t.kind, '#6fd08c'))
                 for t in g.tips if not (t.min <= 1 and t.max >= 100)]
        self.timeline.set(lv, stages, marks, self._real())
        now, soon, always = g.for_level(lv)
        todo = [t for t in now + always if tip_key(t) not in self.done]
        done = [t for t in now + always if tip_key(t) in self.done]
        sections, zdone = self._zone_sections()
        from_build = any(g is x for x in self.state.extra_guides)    # this guide came with the loaded build
        if dcards and from_build:
            sections.append((dtitle, COLORS['gold'], dcards, True))
        sections.append(((f'지금 할 것 (레벨 {lv})' if real == lv else f'레벨 {lv}에서 할 것 (미리보기)'),
                         COLORS['gold'], todo, False))
        if not todo:
            sections.append(('', COLORS['dim'], '이 레벨에 남은 할 일이 없어요. 위 막대에서 다른 레벨을 눌러 볼 수 있어요.', False))
        sections.append(('곧 (5레벨 안)', COLORS['blue'], soon, False))
        if dcards and not from_build:                    # another guide: the build's own changes, folded and named
            sections.append((dtitle, COLORS['dim'], dcards, True))
        sections.append(('한 것', COLORS['good'], done, True))
        if not self.done:                                 # say it once, until the first ✔
            sections.append(('', COLORS['dim'], '카드를 누르면 ✔ 한 것으로 표시돼요 (다시 누르면 취소). '
                                                '내 캐릭터에 했는지는 코치가 몰라서 직접 체크해요.', False))
        y = self.cards.c.yview()[0]
        self.cards.set(sections, self.done | zdone)
        if keep_scroll:
            self.cards.c.yview_moveto(y)

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, title='가이드 파일(.json) 고르기',
                                          filetypes=[('가이드 파일', '*.json'), ('모든 파일', '*.*')])
        if not path:
            return
        try:
            dest = guides.import_file(path)
        except ValueError as exc:
            messagebox.showwarning('가이드 불러오기', str(exc), parent=self)
            return
        self.reload(select=next((g.id for g in guides.load_all() if g.path == dest), None))
        self.state.status('가이드를 불러왔어요. 업데이트해도 계속 남아 있어요.')

    def make_own(self):
        win = tk.Toplevel(self)
        win.title('내 가이드 만들기')
        ttk.Label(win, text='가이드에서 본 팁을 한 줄에 하나씩 적거나 붙여 넣으세요.\n'
                            '형식: "1-12: 내용", "31: 내용", "31+: 내용", "항상: 내용". 레벨 없는 줄은 바로 위 줄 구간에 붙어요.',
                  padding=8).pack(anchor='w')
        box = TextBox(win, height=16, readonly=False)
        box.pack(fill='both', expand=True, padx=8)
        row = ttk.Frame(win, padding=8)
        row.pack(fill='x')
        ttk.Label(row, text='이름').pack(side='left')
        name = tk.StringVar(value='내 레벨링 가이드')
        ttk.Entry(row, textvariable=name, width=30).pack(side='left', padx=4)
        ttk.Label(row, text='원문 링크(선택)').pack(side='left', padx=(10, 2))
        url = tk.StringVar()
        ttk.Entry(row, textvariable=url, width=36).pack(side='left')

        def save():
            try:
                p = guides.save_user(name.get(), box.get(), url.get().strip())
            except ValueError as exc:
                messagebox.showwarning('내 가이드', str(exc), parent=win)
                return
            win.destroy()
            self.reload(select=p.stem)
        button(row, '저장', save).pack(side='right')
