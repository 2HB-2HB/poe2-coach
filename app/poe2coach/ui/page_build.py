"""빌드 탭: PoB2 빌드 코드 불러오기, 요약, 계산 엔진 상태와 업데이트."""
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

from ..build import pob_code
from ..engine import pob
from ..passive.tree import CLASS_KO
from .. import datastore, builds_store
from .gem_board import SkillBoard, parts, both
from .paperdoll import Paperdoll, item_name
from ..craft import moddb
from .common import px, TextBox, button, run_bg, fmt, FONT, FONT_BIG, FONT_B, FlowFrame, COLORS

TILES = [('CombinedDPS', 'DPS'), ('TotalEHP', '실질 생존력(EHP)'), ('Life', '생명력'), ('Res', '원소 저항 (화/냉/번)')]
SHEET = [
    ('공격', [('AverageHit', '타격당 평균 피해'), ('Speed', '초당 공격·시전'), ('CritChance', '치명타 확률'),
            ('HitChance', '명중 확률')]),
    ('방어', [('Armour', '방어도'), ('Evasion', '회피'), ('EnergyShield', '에너지 보호막'), ('ChaosResist', '카오스 저항')]),
    ('자원', [('Mana', '마나'), ('Spirit', '정신력 (남음/전체)'), ('LifeRegenRecovery', '초당 생명력 회복'),
            ('MovementSpeed', '이동 속도')]),
    ('능력치', [('Str', '힘'), ('Dex', '민첩'), ('Int', '지능'), ('BlockChance', '막기 확률')]),
]
PCT = {'CritChance', 'HitChance', 'ChaosResist', 'BlockChance'}
SHOW_STATS = [('CombinedDPS', '주력 스킬 DPS'), ('TotalEHP', '실질 생존력(EHP)'), ('Life', '생명력'),
              ('EnergyShield', '에너지 보호막'), ('Mana', '마나'), ('Spirit', '정신력'),
              ('FireResist', '화염 저항'), ('ColdResist', '냉기 저항'), ('LightningResist', '번개 저항'),
              ('ChaosResist', '카오스 저항')]


def engine_ignored(stats) -> dict:
    """{slot: lines} the PoB2 engine read but could not apply (translated is not applied, review ad6c151)."""
    ign = (stats or {}).get('ignored') if isinstance(stats, dict) else None
    if not isinstance(ign, dict):
        return {}
    return {str(k): int(v) for k, v in ign.items() if isinstance(v, (int, float)) and v > 0}

class NoteLine(tk.Label):
    """A one-or-two line note under the stats, shown only while it has text (replaces the old text box)."""

    COL = {'warn': COLORS['warn'], 'bad': COLORS['bad'], 'good': COLORS['good'], 'dim': COLORS['dim'],
           'gold': COLORS['gold']}

    def __init__(self, parent):
        super().__init__(parent, bg=COLORS['bg'], fg=COLORS['fg'], font=FONT, anchor='w', justify='left')
        self.lines = []
        self.bind('<Configure>', lambda e: self.configure(wraplength=max(300, e.width - 10)))

    def clear(self):
        self.lines = []
        self._show()

    def line(self, s='', *tags):
        if s:
            self.lines.append((s, next((t for t in tags if t in self.COL), '')))
            self._show()

    def write(self, s='', *tags):
        self.line(s.rstrip('\n'), *tags)

    def _show(self):
        if not self.lines:
            if self.winfo_manager():
                self.pack_forget()
            return
        self.configure(text='\n'.join(t for t, _c in self.lines[-3:]),
                       fg=self.COL.get(self.lines[-1][1], COLORS['fg']))
        if not self.winfo_manager():
            self.pack(fill='x', pady=(4, 0), before=self.master.vis)

    def get(self):
        return '\n'.join(t for t, _c in self.lines)


class BuildPage(ttk.Frame):
    title = '빌드'
    tab = '내 빌드'          # menu name (user 2026-12-28); title stays the page key
    icon = 'build'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        # import area: shown until a build is loaded, then folded behind "빌드 가져오기·바꾸기" (UI review)
        self.import_box = ttk.Frame(self)
        self.import_box.pack(fill='x')
        ttk.Label(self.import_box, text='PoB2(Path of Building 2)에서 "내보내기 → 코드 복사"한 빌드 코드를 붙여 넣으세요.',
                  font=FONT_BIG).pack(anchor='w')
        self.code = TextBox(self.import_box, height=3, readonly=False)
        self.code.pack(fill='x', pady=4)
        irow = FlowFrame(self.import_box)                  # all the ways in live inside the fold (UI review)
        irow.pack(fill='x', pady=(0, 6))
        self.paste_btn = button(irow, '복사한 빌드 불러오기', self.paste)
        self.paste_btn.pack(side='left')
        button(irow, '빌드 불러오기', self.load).pack(side='left', padx=6)
        button(irow, '게임 빌드 파일(.build) 열기', self.open_game_builds).pack(side='left')
        button(irow, '📚 빌드 라이브러리', self.open_library).pack(side='left', padx=(6, 0))
        button(irow, '빌드 찾기 (poe.ninja 열기)', self.find_builds).pack(side='left', padx=6)
        ttk.Label(self.import_box, text='빌드 찾기: poe.ninja에서 캐릭터를 열고 PoB 복사(또는 pobb.in 링크 복사) → '
                  '"복사한 빌드 불러오기"를 누르면 바로 들어와요.', foreground='#8e9aab').pack(anchor='w')
        self.import_open = True
        row = ttk.Frame(self)
        row.pack(fill='x')
        self.import_row = row
        self.head_var = tk.StringVar(value='')
        self.import_btn = button(row, '빌드 가져오기·바꾸기 ▸', self.toggle_import)
        self.import_btn_shown = False
        self.calc_btn = button(row, '빌드 계산 (PoB2)', self.calc)
        self.calc_btn.pack(side='left')
        button(row, '📚 빌드 라이브러리', self.open_library).pack(side='left', padx=(6, 0))
        button(row, '🎯 목표 vs 내 것', self.open_upgrades).pack(side='left', padx=(6, 0))
        ttk.Label(row, textvariable=self.head_var, font=FONT_B).pack(side='left', padx=10)
        srow = FlowFrame(self)
        srow.pack(fill='x', pady=(4, 0))
        ttk.Label(srow, text='단계(PoB 세트):').pack(side='left')
        self.stage = ttk.Combobox(srow, width=48, state='readonly')
        self.stage.pack(side='left', padx=4)
        self.stage.bind('<<ComboboxSelected>>', lambda _e: self.pick_stage())
        self.stage_note = tk.StringVar(value='')
        ttk.Label(srow, textvariable=self.stage_note, foreground='#9a978f').pack(side='left', padx=6)
        brow = FlowFrame(self)
        brow.pack(fill='x', pady=(4, 0))
        ttk.Label(brow, text='저장된 빌드:').pack(side='left')
        self.saved = ttk.Combobox(brow, width=44, state='readonly')
        self.saved.pack(side='left', padx=4)
        self.saved.bind('<<ComboboxSelected>>', lambda _e: self.open_saved())
        menu = tk.Menu(brow, tearoff=0)
        menu.add_command(label='이름 바꾸기', command=self.rename_saved)
        menu.add_command(label='목록에서 지우기', command=self.delete_saved)
        menu.add_separator()
        menu.add_command(label='예전 장비를 지금 캐릭터 것으로', command=self.claim_old_gear)
        # a plain button that opens the menu: same height as the boxes beside it (a Menubutton was taller)
        mb = ttk.Button(brow, text='⋯', width=3, style='Tool.TButton')
        mb.configure(command=lambda: menu.tk_popup(mb.winfo_rootx(), mb.winfo_rooty() + mb.winfo_height()))
        mb.pack(side='left')
        ttk.Label(brow, text='   내 캐릭터 레벨').pack(side='left')
        self.char_level = tk.IntVar(value=state.settings.char_level or 0)
        sp = ttk.Spinbox(brow, from_=0, to=100, width=5, textvariable=self.char_level,
                         command=lambda: self.set_char_level(self.char_level.get(), source='직접'))
        sp.pack(side='left', padx=4)
        sp.bind('<Return>', lambda _e: self.set_char_level(self.char_level.get(), source='직접'))
        self.offer_btn = ttk.Button(brow, text='', style='Tool.TButton', command=self._take_offer)
        self._offered = 0                       # a level F6 read without knowing whose it is (waits for a click)
        self._offer_for = None                  # ...and what it was offered for (character, build, level write)
        self._lv_gen = 0                        # counts level writes: a newer one makes an old offer stale
        self.level_note = ttk.Label(brow, text='', foreground='#9a978f')
        self.level_note.pack(side='left')
        self._level_note()
        self.mine = tk.BooleanVar(value=state.settings.build_is_mine)
        ttk.Checkbutton(brow, text='이 빌드는 내 캐릭터예요', variable=self.mine, command=self._set_mine).pack(side='left', padx=8)
        ttk.Label(brow, text='캐릭터').pack(side='left')
        self.char_pick = ttk.Combobox(brow, state='readonly', width=22, postcommand=self._fill_chars)
        self.char_pick.pack(side='left', padx=4)
        self.char_pick.bind('<<ComboboxSelected>>', lambda _e: self._pick_char())
        self._char_keys = []
        self.saved_ids = []
        self.current_id = None
        self.base_xml = None
        self.stage_rows = []
        self.game_builds = []          # when .build files are loaded: one GameBuild per stage
        # 4 summary tiles + the detailed sheet share one grid, so every right edge lines up (user)
        grid = tk.Frame(self, bg=COLORS['bg'])
        grid.pack(fill='x', pady=(8, 0))
        self.tiles = {}
        for col, (key, label) in enumerate(TILES):
            grid.columnconfigure(col, weight=1, uniform='stat')
            f = tk.Frame(grid, bg=COLORS['panel'], highlightthickness=1, highlightbackground=COLORS['line'],
                         padx=10, pady=4)
            f.grid(row=0, column=col, sticky='nsew', padx=(0 if col == 0 else 3, 0 if col == 3 else 3))
            tk.Label(f, text=label, bg=COLORS['panel'], fg=COLORS['dim'], font=FONT).pack(anchor='w')
            v = tk.Label(f, text='-', bg=COLORS['panel'], fg=COLORS['gold'], font=FONT_BIG, anchor='w')
            v.pack(anchor='w')
            self.tiles[key] = v
        self.sheet_btn = tk.Label(grid, text='', bg=COLORS['bg'], fg=COLORS['dim'], font=FONT, cursor='hand2',
                                  anchor='w')
        self.sheet_btn.grid(row=1, column=0, columnspan=2, sticky='w', pady=(4, 0))
        # reference vs real (review 12/19): say what these numbers are, right next to them
        self.kind_lab = tk.Label(grid, text='', bg=COLORS['bg'], fg=COLORS['warn'], font=FONT, anchor='e')
        self.kind_lab.grid(row=1, column=2, columnspan=2, sticky='e', pady=(4, 0))
        self.kind_lab.bind('<Button-1>', lambda _e: self.show_unread())      # which lines are left out
        self.sheet_btn.bind('<Button-1>', lambda _e: self.toggle_sheet())
        # the game's own character window read by F6 (user 2026-12-27): apart from the calculated numbers above
        self.game_lab = tk.Label(grid, text='', bg=COLORS['bg'], fg=COLORS['fg'], font=FONT, anchor='w',
                                 justify='left')
        self.game_lab.grid(row=3, column=0, columnspan=4, sticky='w', pady=(4, 0))
        # fixed character-sheet table (user: the stat list never changes, so no scrolling text)
        self.sheet = {}
        self.sheet_boxes = []
        for col, (title, rows) in enumerate(SHEET):
            box = tk.Frame(grid, bg=COLORS['panel'], highlightthickness=1, highlightbackground=COLORS['line'],
                           padx=10, pady=6)
            box.grid(row=2, column=col, sticky='nsew', padx=(0 if col == 0 else 3, 0 if col == 3 else 3), pady=(2, 0))
            box.columnconfigure(1, weight=1)
            self.sheet_boxes.append(box)
            tk.Label(box, text=title, bg=COLORS['panel'], fg=COLORS['gold'], font=FONT_B, anchor='w').grid(
                row=0, column=0, columnspan=2, sticky='w')
            for r, (key, label) in enumerate(rows, 1):
                tk.Label(box, text=label, bg=COLORS['panel'], fg=COLORS['dim'], font=FONT, anchor='w').grid(
                    row=r, column=0, sticky='w', padx=(0, 8))
                v = tk.Label(box, text='-', bg=COLORS['panel'], fg=COLORS['fg'], font=FONT_B, anchor='e')
                v.grid(row=r, column=1, sticky='e')
                self.sheet[key] = v
        self._sheet_shown(state.settings.build_sheet_open)
        self.out = NoteLine(self)                     # only when there is something to say (warnings, calc errors)
        # game-like view: skill panel (gems + support sockets) and the equipment layout
        vis = ttk.Panedwindow(self, orient='horizontal')
        vis.pack(fill='both', expand=True, pady=(6, 6))
        self.vis = vis
        sk = ttk.Frame(vis)
        vis.add(sk, weight=3)
        ttk.Label(sk, text='스킬 (누르면 젬 화면에서 바꿔 볼 수 있어요)', font=FONT_B).pack(anchor='w')
        self.skills = SkillBoard(sk, on_click=self._skill_clicked, on_hover=self._skill_hover,
                                 on_weapon=self._skill_weapon)
        self.skills.pack(fill='both', expand=True)
        self.skill_hint = ttk.Label(sk, text='', foreground='#9a978f')
        self.skill_hint.pack(anchor='w')
        eq = ttk.Frame(vis)
        vis.add(eq, weight=2)
        ttk.Label(eq, text='장비 (올리면 옵션 · 누르면 아래에 · 오른쪽 클릭 = 빼고 계산)', font=FONT_B).pack(anchor='w')
        self.doll = Paperdoll(eq, on_pick=self._item_clicked, on_remove=self._item_removed, height=300)
        self._preview = None                    # equipment taken off: a preview in this tab only
        state.on_build(self._build_changed)
        self.doll.pack(fill='both', expand=True)
        self.item_box = TextBox(eq, height=6)
        self.item_box.pack(fill='x')
        eng = self.eng_box = ttk.LabelFrame(self, text='PoB2 계산 엔진', padding=6)
        self._eng_before = vis
        # packed at the bottom before the big skills/gear area: a short window squeezes that area, not this line
        # (it showed as a black band at 1280x800, home check 2026-12-21). Hidden once the engine works and is the
        # newest PoB2 (home 2026-12-25: nothing to do there, the room goes to skills and gear); the same check and
        # buttons are in 설정 → 정보 → PoB2 계산 엔진.
        eng.pack(fill='x', side='bottom', before=vis)
        self.engine_var = tk.StringVar(value='확인 전')
        # buttons first, then the text wraps in the room left: a long note squeezed the buttons to ':' (1.6.2 home)
        b1 = button(eng, '엔진 확인', self.check_engine)
        b1.pack(side='right')
        b2 = self.pob_btn = button(eng, '새 버전 확인', self.update_engine)
        b2.pack(side='right', padx=6)
        note = ttk.Label(eng, textvariable=self.engine_var, justify='left')
        note.pack(side='left', fill='x', expand=True)
        eng.bind('<Configure>', lambda e: note.configure(
            wraplength=max(px(200), e.width - b1.winfo_reqwidth() - b2.winfo_reqwidth() - px(40))), add='+')
        self.after(200, self.restore)
        self.after(400, self.check_engine)

    # ------------------------------------------------------------ saved builds
    def _to_cloud(self):
        """Just saved a build: off to the private sync repo now (or a status line saying it is off)."""
        try:
            from .sync_view import saved_here
            saved_here(self.state.app, '빌드')
        except Exception as exc:                            # noqa: BLE001 (saving here already worked)
            print(f'[sync] after save: {type(exc).__name__}', flush=True)

    def fill_saved(self):
        its = builds_store.items()
        self.saved_ids = [i['id'] for i in its]
        kind = {'code': 'PoB 코드', 'files': '빌드 파일'}
        # kind first, long names cut: the kind used to be cut off as "(빌…" (home check 2026-12-21)
        self.saved['values'] = [f'[{kind.get(i["kind"], "빌드")}] ' + (i['name'] if len(i['name']) <= 40 else
                                                                      i['name'][:39] + '…') for i in its]
        if self.current_id in self.saved_ids:
            self.saved.current(self.saved_ids.index(self.current_id))
        else:
            self.saved.set('')

    def restore(self):
        """On launch: open the last build (and its stage) and calculate it right away."""
        cur = builds_store.current()
        if cur is None and self.state.settings.last_build_code:      # builds saved before 1.0.10
            self.code.set(self.state.settings.last_build_code)
            self.load(quiet=True, auto_calc=True)
            return
        self.fill_saved()
        if cur:
            self.open_saved(cur['id'], auto_calc=True)

    def open_saved(self, bid=None, auto_calc=False):
        if bid is None:
            i = self.saved.current()
            if i < 0 or i >= len(self.saved_ids):
                return
            bid = self.saved_ids[i]
        data = builds_store.load(bid)
        if not data:
            messagebox.showwarning('빌드', '저장된 빌드 파일을 읽지 못했어요.', parent=self)
            return
        meta = next((i for i in builds_store.items() if i['id'] == bid), {})
        was_current = (builds_store.index().get('current') == bid)
        if 'mine' in meta:
            self._mine_flag(meta['mine'])
        elif was_current:                        # saved before 2.1.7: the open build keeps the old switch
            builds_store.set_mine(bid, self.state.settings.build_is_mine)
        else:
            self._mine_flag(False)
        self.current_id = bid
        builds_store.set_current(bid)
        if data.get('kind') == 'files':
            files = [(f.get('name', ''), str(f.get('text', '')).encode('utf-8')) for f in data.get('files') or []]
            self.apply_game_builds(files, stage=meta.get('stage', 0), save=False, stage_title=meta.get('stage_title'),
                                   stage_key=meta.get('stage_key'))
        else:
            self.code.set(data.get('code', ''))
            self.load(quiet=True, stage=meta.get('stage'), save=False)
        self.fill_saved()
        self.state.status(f'저장된 빌드 "{meta.get("name", "")}"를 불러왔어요.')
        if auto_calc and self.state.build_xml:
            self.calc(quiet=True)

    def rename_saved(self):
        from tkinter import simpledialog
        if not self.current_id:
            return
        meta = next((i for i in builds_store.items() if i['id'] == self.current_id), {})
        name = simpledialog.askstring('빌드 이름', '이 빌드 이름:', initialvalue=meta.get('name', ''), parent=self)
        if name:
            builds_store.rename(self.current_id, name)
            self.fill_saved()

    def delete_saved(self):
        if not self.current_id:
            return
        if messagebox.askyesno('빌드', '이 빌드를 저장 목록에서 지울까요? (게임 파일은 그대로예요)', parent=self):
            builds_store.delete(self.current_id)
            self.current_id = None
            self.fill_saved()

    def _remember_stage(self):
        if self.current_id:
            i = self.stage.current()
            title = self.stage_rows[i][1] if 0 <= i < len(self.stage_rows) else None
            key = getattr(self.game_builds[i], 'stage_key', None) if self.game_builds and 0 <= i < len(self.game_builds) else None
            builds_store.set_current(self.current_id, i, title=title, key=key)

    # ------------------------------------------------------------ character level -> stage
    def stage_ranges(self):
        if self.game_builds:
            return [g.level_range if g.level_range != (1, 100) else None for g in self.game_builds]
        return [builds_store.range_from_title(t) for _i, t in self.stage_rows]

    def _set_mine(self):
        self.state.settings.build_is_mine = bool(self.mine.get())
        self.state.settings.save()
        if self.current_id:
            builds_store.set_mine(self.current_id, self.state.settings.build_is_mine)
        if self.state.settings.build_is_mine and self.state.build is not None:
            self.state.claim_character(self.state.build)        # now it's a character (level, gear)
        self.state.status(self.state.input_summary())
        if self.state.build:
            self.show_summary()

    def _level_note(self):
        lv = self.state.settings.char_level or 0
        self.level_note.configure(
            text='미등록 · 게임에서 캐릭터 창(C)을 연 채로 F6 (또는 직접 입력)' if not lv
            else '(게임에서 F6으로 다시 읽을 수 있어요 · 0 = 지우기)')

    def _stage_needs(self, a, b):
        """Ascendancy passive names stage b takes that stage a doesn't; None when that can't be worked out."""
        try:
            from ..build import game_build
            return game_build.stage_needs(self.game_builds[a], self.game_builds[b], self.state.get_tree())
        except Exception:
            return None

    def _held_text(self, i, need) -> str:
        if need is None:                           # a failed check is never a pass (review 1b3ed54)
            return f'레벨로는 "{self.stage_rows[i][1]}" 단계지만 전직 조건을 확인하지 못해서 그대로 뒀어요. 맞으면 단계를 직접 고르세요'
        names = ', '.join(need[:3]) + (f' 외 {len(need) - 3}개' if len(need) > 3 else '')
        return (f'레벨로는 "{self.stage_rows[i][1]}" 단계지만 전직 노드({names})가 더 필요해서 그대로 뒀어요. '
                '찍었으면 단계를 직접 고르세요')

    def _stage_held(self, i) -> str:
        """Why a level-picked .build stage isn't switched to on its own ('' = fine): it takes ascendancy passives the
        stage in use doesn't, and nothing tells the coach those were taken (review 040d16a: e.g. Cluster swap needs
        Maligaro's Workshop). The player can still pick it by hand."""
        cur = self.stage.current() if self.stage_rows else -1
        if not self.game_builds or i is None or cur is None or cur < 0 or i <= cur or i >= len(self.game_builds):
            return ''
        need = self._stage_needs(cur, i)
        return '' if need == [] else self._held_text(i, need)

    def _level_stage_for_new(self):
        """Stage for a freshly opened .build pack: the one for the saved level, but never past a stage that takes
        ascendancy passives the first stage doesn't (counted from the first stage, not step by step: review 91a1895,
        65 A / 75 A+X / 90 A+X must stop at 65 for both 75 and 90). -> (index, why held)."""
        want = builds_store.stage_for_level(self.stage_ranges(), self.state.settings.char_level)
        if want is None:
            return 0, ''
        held = ''
        for j in range(want, 0, -1):
            need = self._stage_needs(0, j)
            if need == []:
                return j, held
            held = held or self._held_text(want, need)
        return 0, held

    def _offer_owner(self):
        from .. import gear_store
        return (gear_store.owner(), id(self.state.build), self._lv_gen)

    def offer_level(self, lv):
        self._offered = int(lv)
        self._offer_for = self._offer_owner()
        self.offer_btn.configure(text=f'F6 레벨 {lv} 넣기')
        if not self.offer_btn.winfo_ismapped():
            # the row is a FlowFrame: its children are PLACED after the first layout, so pack(before=...) fails
            # (home 2026-12-27: TclError "isn't packed" lost the level); pack it, then let the row lay out again
            self.offer_btn.pack(side='left', padx=2)
            self._reflow_row(self.offer_btn)

    def _reflow_row(self, w):
        row = w.master
        if hasattr(row, '_reflow'):
            try:
                row._reflow(force=True)
            except tk.TclError:
                pass

    def _drop_offer(self):
        self._offered, self._offer_for = 0, None
        try:
            if self.offer_btn.winfo_manager():
                self.offer_btn.pack_forget()
                self.offer_btn.place_forget()
                self._reflow_row(self.offer_btn)
        except tk.TclError:
            pass

    def _take_offer(self):
        lv, made_for = self._offered, self._offer_for
        self._drop_offer()
        if not lv:
            return
        if made_for != self._offer_owner():
            # another character/build is open now, or a newer level was written since: the old number may be
            # someone else's (review 170ce89), so it is not used
            self.state.status(f'레벨 {lv} 제안은 지난 것이라 넣지 않았어요 (캐릭터·빌드가 바뀌었거나 새 레벨이 들어옴)')
            return
        self.set_char_level(lv, source='화면에서 읽음 (확인)')

    def claim_old_gear(self):
        """The gear registered before 2.1.6 went to the wrong character: give it to the character in use."""
        from .. import gear_store
        own = gear_store.owner()
        if not own:
            messagebox.showinfo('예전 장비', '먼저 내 캐릭터 빌드를 열어 주세요 ("이 빌드는 내 캐릭터예요" 체크).', parent=self)
            return
        first = gear_store.first_owner()
        if first == own:
            messagebox.showinfo('예전 장비', '예전 장비는 이미 지금 캐릭터 것이에요.', parent=self)
            return
        if not messagebox.askyesno('예전 장비', f'예전에 등록한 장비를 {self.char_label(own, 0)} 것으로 바꿀까요?\n'
                                   f'(지금 주인: {self.char_label(first, 0) if first else "없음"} · 아무 파일도 지우지 않아요)',
                                   parent=self):
            return
        gear_store.claim_default(own)
        if self.state.build_xml:
            self.calc(quiet=True)

    def _mine_flag(self, value):
        """Set 'this build is my character' before the build goes in (review 8371c88: a reference build never
        takes over a character's level or gear)."""
        self.state.settings.build_is_mine = bool(value)
        if hasattr(self, 'mine'):
            self.mine.set(bool(value))

    # ------------------------------------------------------------ characters (one record per class/ascendancy)
    @staticmethod
    def char_label(key, level):
        from .. import builds_store
        cls, _, asc = (key or '/').partition('/')
        parts = [builds_store.CLASS_KR.get(cls, cls)] + ([builds_store.asc_kr(asc)] if asc else [])
        return ' · '.join(p for p in parts if p) + (f' ({level})' if level else '')

    def _fill_chars(self):
        from .. import chars, gear_store
        rows = [(k, lv) for k, lv, _t in chars.known() if chars.build_of(k)]
        self._char_keys = [k for k, _lv in rows]
        self.char_pick['values'] = [self.char_label(k, lv) for k, lv in rows]
        cur = gear_store.owner()
        if cur in self._char_keys:
            self.char_pick.current(self._char_keys.index(cur))

    def _pick_char(self):
        """Switch to another character: its last build (with its own level and gear)."""
        from .. import chars
        i = self.char_pick.current()
        if not 0 <= i < len(self._char_keys):
            return
        bid = chars.build_of(self._char_keys[i])
        if bid and builds_store.load(bid) and bid != self.current_id:
            self.open_saved(bid, auto_calc=True)

    def set_char_level(self, level, source=''):
        """Remember the level and switch to the stage for it. Returns the stage title picked (or '')."""
        try:
            level = int(level)
        except (TypeError, ValueError, tk.TclError):
            return ''
        level = max(0, min(100, level))
        self._lv_gen += 1                          # any level write (F6 sure read, typed, offer taken) ends an offer
        if self._offered:
            self._drop_offer()
        self.char_level.set(level)
        self.state.settings.char_level = level
        self.state.settings.save()
        from .. import chars, gear_store
        chars.set_level(gear_store.owner(), level)       # this character's own level
        self._level_note()
        title = ''
        i = builds_store.stage_for_level(self.stage_ranges(), level) if level else None
        held = self._stage_held(i)
        if held:                                   # the level says a later stage, its ascendancy nodes aren't known
            i, title = None, ''
        if i is not None and len(self.stage_rows) > 1 and i != self.stage.current():
            self.stage.current(i)
            self.pick_stage()
            title = self.stage_rows[i][1]
        elif i is not None and i < len(self.stage_rows):
            title = self.stage_rows[i][1]
        guide = self.state.app.pages.get('레벨 가이드') if self.state.app else None
        if guide is not None and level and hasattr(guide, 'level'):
            guide.level.set(level)
            guide.show()
        if level:
            self.state.status(f'캐릭터 레벨 {level}' + (f' ({source})' if source else '')
                              + (f' → 단계 "{title}"' if title else '') + (f' · {held}' if held else ''))
        return title

    def paste(self):
        """One press: read the clipboard once (PoB code or a pobb.in link) and load it (user 2026-12-20)."""
        try:
            text = self.clipboard_get()
        except tk.TclError:
            self.state.status('클립보드가 비어 있어요. poe.ninja나 PoB2에서 빌드를 먼저 복사해 주세요.')
            return
        pid = pob_code.pobb_id(text)
        if not pid:
            self.code.set(text)
            self.load()
            return

        def work():
            return pob_code.fetch_pobb(pid)

        def done(code):
            self.code.set(code)
            self.load()

        def fail(exc):
            messagebox.showwarning('빌드', f'pobb.in 링크의 빌드를 못 받았어요: {str(exc)[:80]}', parent=self)
        run_bg(self, work, done, fail, state=self.state, busy='pobb.in에서 빌드 받는 중...')

    def find_builds(self):
        """Open poe.ninja's build list for this league (and my ascendancy) in the browser. Nothing is fetched."""
        import webbrowser
        b = getattr(self.state, 'build', None)
        asc = getattr(b, 'ascendancy', '') if b else ''
        webbrowser.open(pob_code.ninja_builds_url(self.state.settings.league or '', asc))
        self.state.status('poe.ninja를 열었어요. 캐릭터에서 PoB 코드를 복사한 뒤 "복사한 빌드 불러오기"를 눌러 주세요.')

    def load(self, quiet=False, stage=None, save=True, auto_calc=False):
        try:
            xml = pob_code.decode(self.code.get())
            s = pob_code.summary(xml)
            st = pob_code.stages(xml)
        except Exception as exc:
            if not quiet:
                messagebox.showwarning('빌드', f'빌드 코드를 읽지 못했어요: {exc}', parent=self)
            return
        self.base_xml = xml
        self.game_builds = []
        self.state.extra_guides = []
        self.stage_rows = st['specs']
        self.stage['values'] = [t for _i, t in st['specs']] or ['(하나뿐)']
        active = st['active'][0]
        self.stage.current(max(0, min(active, len(st['specs'])) - 1) if st['specs'] else 0)
        self.stage_note.set(f'단계 {len(st["specs"])}개' if len(st['specs']) > 1 else '')
        if save:
            self._mine_flag(False)             # a pasted code is a reference until ticked
            # saved FIRST, so the skill weapon-set choices used are this build's, never the previous one's
            # (review 9e3e310: set_build used to read builds_store.current() before the new id existed)
            cls = CLASS_KO.get(s.class_name, s.class_name)
            self.current_id = builds_store.save_code(self.code.get(), f'{cls} {s.ascendancy or ""} 레벨 {s.level}'.replace('  ', ' '))
        cur = builds_store.current()
        self.state.set_build(xml, s, build_id=self.current_id if save else (cur['id'] if cur else ''))
        self.state.settings.last_build_code = self.code.get()
        self.state.settings.save()
        if save:
            builds_store.set_mine(self.current_id, self.state.settings.build_is_mine)
            self.fill_saved()
            self._to_cloud()
        self.show_summary()
        want = builds_store.stage_for_level(self.stage_ranges(), self.state.settings.char_level)
        if want is None and stage is not None and 0 <= stage < len(self.stage_rows):
            want = stage
        if want is not None and len(self.stage_rows) > 1 and want != self.stage.current():
            self.stage.current(want)
            self.pick_stage()
        if auto_calc:
            self.calc(quiet=True)

    def open_library(self):
        from .library_view import LibraryWindow
        w = getattr(self, '_library', None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        self._library = LibraryWindow(self.winfo_toplevel(), self.open_library_guide)

    def open_library_guide(self, gid):
        """Open one library guide: its saved build when it was opened before, else its files as a new build."""
        from .. import build_library
        e = next((x for x in build_library.entries() if x['id'] == gid), None)
        if not e:
            return
        sid = e.get('saved_id')
        keep_title, keep_key, keep_mine, widen = None, None, False, False
        if sid and builds_store.load(sid):
            if e.get('new_files'):
                ans = messagebox.askyesnocancel(
                    '빌드 라이브러리',
                    f"이 가이드에 새 단계 {e['new_files']}개가 들어왔어요.\n\n"
                    '예: 새 단계까지 넣은 사본으로 열어요 (지금 단계 유지, 기존 빌드는 그대로 둬요)\n'
                    '아니오: 기존 빌드를 그대로 열어요', parent=self)
                if ans is None:
                    return
                if ans:
                    widen = True
                    item = next((i for i in builds_store.items() if i.get('id') == sid), {})
                    keep_title, keep_key = item.get('stage_title'), item.get('stage_key')
                    keep_mine = bool(item.get('mine'))            # the copy stays the same character's
                else:
                    build_library.clear_new(gid)
            if not widen:
                self.open_saved(sid, auto_calc=True)
                return
        files = build_library.files_of(gid)
        if not files:
            return
        before = self.current_id
        ok = self.apply_game_builds(files, stage_title=keep_title, stage_key=keep_key, mine=keep_mine) if widen \
            else self.apply_game_builds(files)
        if not ok or not self.current_id or self.current_id == before:
            return                     # nothing new was saved: never rename or link the build that was open
        if self.current_id:
            who = ' · '.join(a for a in e.get('authors', []) if a)
            builds_store.rename(self.current_id, (f'{who} · ' if who else '') + (e.get('title_kr') or gid))
            build_library.set_saved(gid, self.current_id)
            self.fill_saved()
        if self.state.build_xml:
            self.calc(quiet=True)

    def open_game_builds(self):
        """Load one or more game Build Planner files (e.g. Mobalytics 'Build Planner Export'); each file = one stage."""
        from tkinter import filedialog
        from ..build import game_build
        paths = filedialog.askopenfilenames(parent=self, title='게임 빌드 플래너 파일 고르기 (여러 개 가능)',
                                            filetypes=[('POE2 빌드 플래너', '*.build'), ('모든 파일', '*.*')])
        if paths:
            self.load_game_builds(paths)

    def load_game_builds(self, paths):
        files, bad = [], []
        for p in paths:
            try:
                files.append((p, Path(p).read_bytes()))
            except OSError as exc:
                bad.append(f'{p}: {exc}')
        if bad:
            messagebox.showwarning('빌드 파일', '읽지 못한 파일:\n' + '\n'.join(bad[:5]), parent=self)
        self.apply_game_builds(files)

    def apply_game_builds(self, files, stage=0, save=True, stage_title=None, stage_key=None, mine=False):
        import hashlib
        from ..build import game_build
        gbs, bad, kept = [], [], []
        for name, raw in files:
            try:
                g = game_build.parse(raw, str(name))
                text = raw.decode('utf-8-sig', 'replace')
                g.stage_key = hashlib.sha1(text.encode('utf-8')).hexdigest()[:12]   # same as the saved copy's
                gbs.append(g)
                kept.append((name, text))
            except ValueError as exc:
                bad.append(f'{name}: {exc}')
        if bad:
            messagebox.showwarning('빌드 파일', '읽지 못한 파일:\n' + '\n'.join(bad[:5]), parent=self)
        if not gbs:
            return False
        gbs = game_build.sort_stages(gbs)
        try:
            self.state.get_tree()
        except Exception as exc:
            messagebox.showwarning('빌드 파일', f'패시브 트리 데이터를 불러오지 못했어요: {exc}', parent=self)
            return False
        if save:                       # only now, after every check passed (review 26c1c71)
            self._mine_flag(mine)      # a new build is a reference unless this import says otherwise
        self.game_builds = gbs
        self.base_xml = None
        seen = {}
        self.stage_rows = []
        for i, g in enumerate(gbs, 1):            # same title twice (same name, other content): tell them apart
            seen[g.stage_title] = seen.get(g.stage_title, 0) + 1
            n = seen[g.stage_title]
            self.stage_rows.append((i, g.stage_title if n == 1 else f'{g.stage_title} ({n})'))
        self.stage['values'] = [t for _i, t in self.stage_rows]
        self.stage.current(0)
        self.code.set(f'(게임 빌드 파일 {len(gbs)}개를 불러왔어요: {gbs[0].author or ""})')
        self.state.extra_guides = [game_build.guide_from(gbs)]
        if save:
            name = re.sub(r'\s+', ' ', gbs[-1].name)[:40] + (f' 외 {len(gbs) - 1}개' if len(gbs) > 1 else '')
            self.current_id = builds_store.save_files(kept, name)
            builds_store.set_mine(self.current_id, self.state.settings.build_is_mine)
            self.fill_saved()
            self._to_cloud()
        held = ''
        if not save and not stage_title and stage is not None:
            # saved before 2.0.9: the index was into the old name order; find that stage's title there
            old = sorted(gbs, key=lambda g: (g.level_range == (1, 100), g.level_range, g.name))
            if 0 <= stage < len(old):
                stage_title = old[stage].stage_title
        by_key = [k for k, g in enumerate(gbs) if stage_key and getattr(g, 'stage_key', None) == stage_key]
        by_title = [k for k, (_i, t) in enumerate(self.stage_rows) if stage_title and t == stage_title]
        if by_key:
            want = by_key[0]                # the exact file that was picked (titles can repeat)
        elif by_title:
            want = by_title[0]              # the stage saved by name (order may differ between versions)
        elif not save and stage is not None and 0 <= stage < len(gbs):
            want = stage                    # reopening a saved pack: exactly the stage it was left on (review 1b3ed54)
        else:
            want, held = self._level_stage_for_new()
        self.stage.current(want)
        self.pick_stage()
        if held:
            self.state.status(held)
        return True

    def stage_xml(self, i):
        """(xml, note, notes) for stage i, without switching to it. None when it can't be made."""
        if self.game_builds:
            from ..build import game_build
            if not 0 <= i < len(self.game_builds):
                return None
            xml, notes = game_build.to_pob_xml(self.game_builds[i], self.state.get_tree())
            return xml, f'레벨 {pob_code.summary(xml).level}로 계산 · 단계 {len(self.game_builds)}개', notes
        if not self.base_xml or not 0 <= i < len(self.stage_rows):
            return None
        spec_index, title = self.stage_rows[i]
        item_set, skill_set = pob_code.matching_sets(self.base_xml, spec_index)
        xml = pob_code.with_stage(self.base_xml, spec_index, item_set, skill_set)
        nums = [int(n) for n in re.findall(r'\d+', title)[1:]]   # 'Levels 15 to 27' -> [15, 27]
        note = f'장비 세트 {item_set or "-"} · 스킬 세트 {skill_set or "-"}'
        if nums and 1 <= max(nums) <= 100:
            xml = pob_code.with_level(xml, max(nums))
            note += f' · 레벨 {max(nums)}로 계산'
        return xml, note, None

    def pick_stage(self):
        """Guide builds: switch passive tree + matching item set + skill set together, like PoB's dropdowns."""
        self._remember_stage()
        i = self.stage.current()
        try:
            got = self.stage_xml(i)
        except ValueError as exc:
            messagebox.showwarning('빌드 파일', str(exc), parent=self)
            return
        if got is None:
            return
        xml, note, notes = got
        self.stage_note.set(note)
        self.state.set_build(xml, pob_code.summary(xml), delta=self._delta(i, xml))
        self.show_summary()
        if notes:
            self.out.line()
            self.out.line('게임 빌드 파일에서 만든 빌드라 아래처럼 계산해요:', 'bold')
            for n in notes:
                self.out.line('  · ' + n, 'dim')

    def _delta(self, i, xml):
        """What changes from the stage before (gems in / out, gear slots changed, passive points): the level
        guide shows this first (UI review). None for the first stage or when it can't be worked out."""
        if i <= 0:
            return None
        try:
            prev = self.stage_xml(i - 1)
            a, b = pob_code.summary(prev[0]), pob_code.summary(xml)
        except Exception:                                   # noqa: BLE001 - only a hint
            return None

        def gems(s):
            return {g.name for grp in s.groups for g in grp.gems}

        def gear(s):
            return {slot: (item_name(it.text)[1], it.text) for slot, it in (s.items or {}).items()}
        ga, gb = gems(a), gems(b)
        ia, ib = gear(a), gear(b)
        titles = [r[1] for r in self.stage_rows] if self.stage_rows else []
        return {'from': titles[i - 1] if i - 1 < len(titles) else f'{i}단계',
                'to': titles[i] if i < len(titles) else f'{i + 1}단계',
                'gems_in': sorted(gb - ga), 'gems_out': sorted(ga - gb),
                'gear': sorted((slot, (ia.get(slot) or ('', ''))[0], (ib.get(slot) or ('', ''))[0],
                                (ib.get(slot) or ('', ''))[1]) for slot in set(ia) | set(ib)
                               if (ia.get(slot) or ('',))[0] != (ib.get(slot) or ('',))[0]),
                'points': len(b.nodes) - len(a.nodes)}

    def toggle_import(self, show=None):
        show = (not self.import_open) if show is None else show
        if show and not self.import_open:
            self.import_box.pack(fill='x', before=self.import_row)
        elif not show and self.import_open:
            self.import_box.pack_forget()
        self.import_open = show
        self.import_btn.configure(text='빌드 가져오기·바꾸기 ' + ('▾' if show else '▸'))

    def show_summary(self, stats=None):
        pv = self._preview
        if pv is not None and pv['base'] is not self.state.build_xml:   # another build / stage / gem change
            self._preview = pv = None
            self.doll.removed = set()
        s = pv['s'] if pv else self.state.build
        o = self.out
        o.clear()
        if not s:
            return
        if not self.import_btn_shown:                   # a build is open: the code box folds away
            self.import_btn.pack(side='left', before=self.calc_btn, padx=(0, 6))
            self.import_btn_shown = True
            self.toggle_import(False)
        cls = CLASS_KO.get(s.class_name, s.class_name)
        asc = '' if s.ascendancy in ('', 'None') else s.ascendancy
        src = '내 캐릭터' if self.mine.get() else '참고 빌드'
        self.head_var.set(f'{datastore.ko_name(s.main_skill)} {asc or cls} · {src} · 빌드 레벨 {s.level}')
        self.head_var.set(self.head_var.get() + f' · {cls} · 패시브 {len(s.nodes)}개')
        if s.tree_version and not s.tree_version.startswith('1_0'):
            o.line(f'※ 이 빌드는 예전 패시브 트리({s.tree_version.replace("_", ".")})로 저장돼 있어요. PoB2 계산은 그 트리로 '
                   '하지만, 패시브 길(게임 화살표)은 1.0 트리 기준이라 일부 노드가 다를 수 있어요. '
                   'PoB2에서 트리를 1.0으로 바꿔 다시 복사하면 가장 정확해요.', 'warn')
        self.skills.mine_sets = dict(getattr(self.state, 'skill_sets', {}) or {})
        self.skills.set(s.groups, s.main_group)
        self.doll.set(s.items)
        if self.doll.removed:
            self.head_var.set(self.head_var.get() + f' · 장비 {len(self.doll.removed)}칸 뺀 미리보기 (이 화면만, 다른 탭은 원래 빌드)')
        self.item_box.clear()
        self.item_box.line('장비 칸을 누르면 그 아이템 옵션이 여기 나와요.', 'dim')
        if pv:
            stats = pv['stats']
            if pv.get('error'):
                o.line(f'장비 뺀 미리보기: 계산 실패 ({pv["error"]}). "빌드 계산 (PoB2)"를 누르면 다시 해요.', 'warn')
            elif stats is None:
                o.line('장비 뺀 미리보기: PoB2 계산 중...', 'dim')
        else:
            stats = stats or (self.state.build_stats or {}).get('stats') or s.stats
        self._fill_tiles(stats or {}, preview=bool(pv))
        self.show_game_stats()
        self._fill_sheet(stats or {}, preview=bool(pv))
        if self.game_builds:
            o.line('※ 게임 빌드 파일(.build)에는 장비 옵션 수치가 없어서 저항·생명력·방어가 실제보다 낮게 나와요. '
                   '참고용으로 보세요 (내 장비를 등록하면 그 수치로 계산해요).', 'warn')
        if not stats and not pv:
            if self.state.engine_ok is False:
                o.line('능력치: 계산 엔진 미연결 (아래 "PoB2 계산 엔진" 상태를 보세요). 고장이 아니라 아직 계산을 못 한 거예요.', 'warn')
            else:
                o.line('능력치: 아직 계산 안 함 ("빌드 계산 (PoB2)")', 'dim')

    def _sheet_shown(self, on):
        for b in self.sheet_boxes:
            if on:
                b.grid()
            else:
                b.grid_remove()
        self.sheet_btn.configure(text=('▾ 세부 능력치 접기' if on else '▸ 세부 능력치 (공격·방어·자원·능력치)'))

    def toggle_sheet(self):
        on = not self.state.settings.build_sheet_open
        self.state.settings.build_sheet_open = on
        self.state.settings.save()
        self._sheet_shown(on)

    def _fill_sheet(self, stats, preview=False):
        game_sp = None if preview else self._game_spirit(stats)
        for key, lab in self.sheet.items():
            v = stats.get(key)
            col = COLORS['fg']
            if key == 'MovementSpeed':
                m = stats.get('EffectiveMovementSpeedMod')
                txt = f'{(m - 1) * 100:+.0f}%' if m is not None else '-'
            elif key == 'Spirit':
                u = stats.get('SpiritUnreserved')
                txt = (f'{fmt(u)} / {fmt(v)}' if u is not None else fmt(v)) if v is not None else '-'
                if u is not None and u < 0:
                    col = COLORS['bad']
                if game_sp is not None and v is not None and u is not None and round(v) != round(game_sp):
                    # the game window's total decides what fits: 350 in game vs 360 here with 355 reserved is
                    # 5 short, not 5 left (review ddffe7e). The reserved amount is still the plan's own number.
                    used = v - u
                    txt = f'확인 필요 · 게임 {fmt(game_sp)} / 예약 {fmt(used)}'
                    col = COLORS['bad'] if used > game_sp else COLORS['warn']
            elif key in ('Str', 'Dex', 'Int'):
                req = stats.get('Req' + key)
                txt = (f'{v:.0f}' + (f' / 필요 {req:.0f}' if req else '')) if v is not None else '-'
                if v is not None and req and v < req:
                    col = COLORS['warn'] if self._reference() else COLORS['bad']
            elif key in PCT:
                txt = f'{v:.0f}%' if v is not None else '-'
                if key == 'ChaosResist' and v is not None and v < 0:
                    col = COLORS['warn'] if self._reference() else COLORS['bad']
            elif key == 'Speed':
                txt = f'{v:.2f}' if v is not None else '-'
            else:
                txt = fmt(v) if v is not None else '-'
            lab.configure(text=txt, fg=col if v is not None or key == 'MovementSpeed' and txt != '-' else COLORS['dim'])

    def _reference(self) -> str:
        """'' = my character with my gear; otherwise a short note on why these are reference numbers."""
        if self.game_builds:
            return '참고값 · 장비 옵션 미포함 (게임 빌드 파일)'
        if not self.mine.get():
            return '참고 빌드 계산값 · 내 캐릭터 아님'
        from .page_item import slot_ko
        # an untranslated line on applied gear never reaches PoB2, a translated line PoB2 does not know is skipped by
        # it: either one means reference numbers, never "내 캐릭터 기준" in green (reviews 4aacdae, 9bed4c8: both shown)
        part = getattr(self.state, 'gear_partial', None) or {}
        ign = engine_ignored(getattr(self.state, 'build_stats', None))
        why = []
        if part:
            why.append(f'미번역 {sum(part.values())}줄 ({", ".join(slot_ko(k) for k in sorted(part))})')
        if ign:
            why.append(f'계산 엔진이 모르는 옵션 {sum(ign.values())}줄 ({", ".join(slot_ko(k) for k in sorted(ign))})')
        if why:
            return '참고값 · 내 장비 기준, ' + ' · '.join(why) + ' 제외'
        return ''

    def show_unread(self):
        """Click on "참고값 · ... 미번역 N줄": the untranslated lines of my gear in this calculation, per slot."""
        part = getattr(self.state, 'gear_partial', None) or {}
        if not part:
            return
        from .. import gear_store
        from .page_item import slot_ko
        detail = gear_store.unread_detail(set(part))
        win = tk.Toplevel(self)
        win.title('계산에서 빠진 줄 (미번역)')
        win.configure(bg=COLORS['bg'])
        t = tk.Text(win, width=70, height=min(30, 4 + sum(len(v) + 2 for v in detail.values())), bg=COLORS['panel'],
                    fg=COLORS['fg'], font=FONT, wrap='word', relief='flat')
        t.pack(fill='both', expand=True, padx=8, pady=8)
        for slot in sorted(detail):
            t.insert('end', f'{slot_ko(slot)} ({len(detail[slot])}줄)\n')
            for ln in detail[slot]:
                t.insert('end', f'  · {ln}\n')
            t.insert('end', '\n')
        t.configure(state='disabled')

    def _game_key(self):
        """Whose game window to show: the character in use, or the one with the loaded build's class/ascendancy."""
        from .. import chars, gear_store
        if self.state.settings.build_is_mine and gear_store.owner():
            return gear_store.owner()
        b = self.state.build
        cls = getattr(b, 'class_name', '') if b is not None else ''
        asc = getattr(b, 'ascendancy', '') if b is not None else ''
        return chars.find(cls, asc if asc not in ('', 'None') else None) if cls else None

    def show_game_stats(self):
        """One line: the numbers F6 read from the game's character window (C), with when and for whom."""
        import time as _time
        from .. import chars
        key = self._game_key()
        st = chars.stats_of(key) if key else None
        if not st:
            self.game_lab.configure(text='')
            return
        res = []
        for k, name in (('fire', '화'), ('cold', '냉'), ('lightning', '번'), ('chaos', '카')):
            r = st.get(k)
            if isinstance(r, dict):
                over = f"({r['max']})" if r.get('max') not in (None, r['value']) else ''
                res.append(f"{name} {r['value']}{over}")
        parts = [f"{n} {st[k]:,}" for k, n in (('life', '생명력'), ('es', '에너지 보호막'), ('mana', '마나'),
                                               ('spirit', '정신력')) if k in st]
        attrs = [st.get(k) for k in ('str', 'dex', 'int')]
        if all(a is not None for a in attrs):
            parts.append('힘/민/지 ' + '/'.join(str(a) for a in attrs))
        parts += [f"{n} {st[k]}%" for k, n in (('armour', '방어도'), ('evasion', '회피'), ('block', '막기')) if k in st]
        when = _time.strftime('%m/%d %H:%M', _time.localtime(st.get('at', 0)))
        who = self.char_label(key, 0) + (f" {st['level']}레벨" if st.get('level') else '')
        defence = [p for p in parts if p.split()[0] in ('방어도', '회피', '막기')]
        main = [p for p in parts if p not in defence]
        lines = [f'🎮 게임 캐릭터 창 · {who} · F6 {when} (계산값 아님, 게임 화면 그대로)', '   ' + ' · '.join(main)]
        if defence or res:
            lines.append('   ' + ' · '.join(defence + (['저항 ' + '  '.join(res)] if res else [])))
        self.game_lab.configure(text='\n'.join(lines))

    def _game_spirit(self, stats):
        """The game window's total spirit when it describes the calculated character (mine, same level), else None."""
        from .. import chars
        if not stats or self._reference():
            return None
        key = self._game_key()
        game = chars.stats_of(key) if key else None
        if not game:
            return None
        b = self.state.build
        calc_lv = getattr(b, 'level', None) if b is not None else None
        if game.get('level') and calc_lv and int(calc_lv) != int(game['level']):
            return None
        g = game.get('spirit')
        g = g.get('value') if isinstance(g, dict) else g
        return g

    def _game_diff(self, stats):
        """What the PoB2 numbers get wrong against the game's own window (F6): ['생명력 1,397→1,187', ...]."""
        from .. import chars
        key = self._game_key()
        game = chars.stats_of(key) if key else None
        if not game or not stats:
            return []
        b = self.state.build
        calc_lv = getattr(b, 'level', None) if b is not None else None
        if game.get('level') and calc_lv and int(calc_lv) != int(game['level']):
            # a level-90 calculation vs a level-68 window isn't an engine error: say the two aren't comparable
            return None
        out = []
        for calc, mine, name in (('Life', 'life', '생명력'), ('EnergyShield', 'es', '보호막'), ('Mana', 'mana', '마나'),
                                 ('Spirit', 'spirit', '정신력'), ('Str', 'str', '힘'), ('Dex', 'dex', '민첩'),
                                 ('Int', 'int', '지능'), ('FireResist', 'fire', '화염'), ('ColdResist', 'cold', '냉기'),
                                 ('LightningResist', 'lightning', '번개'), ('ChaosResist', 'chaos', '카오스')):
            c, g = stats.get(calc), game.get(mine)
            g = g.get('value') if isinstance(g, dict) else g
            if c is None or g is None:
                continue
            res = calc.endswith('Resist')
            # resists: points; spirit: exact (reservation fits or not by one point); the rest: 3 %
            tol = 2 if res else (0.5 if calc == 'Spirit' else max(2, abs(g) * 0.03))
            if abs(c - g) > tol:
                out.append(f'{name} {c:,.0f}→{g:,}')
        return out

    def _fill_tiles(self, stats, preview=False):
        import time as _time
        from .. import chars
        ref = self._reference()
        game = chars.stats_of(self._game_key()) if not ref else None
        diff = self._game_diff(stats) if not ref else []
        if preview and game:
            # gear taken off on purpose: not the character the game window shows (review 0cb107d)
            self.kind_lab.configure(text='비교 조건 다름 · 장비 뺀 미리보기 (원래 장비로 돌리면 게임 창과 비교)',
                                    fg=COLORS['dim'])
        elif diff is None:
            from .. import chars
            g = chars.stats_of(self._game_key()) or {}
            self.kind_lab.configure(text=f"비교 조건 다름 · 게임 창 {g.get('level')}레벨 / 계산 {self.state.build.level}레벨 "
                                         f"(마지막 F6 기준)", fg=COLORS['dim'])
        elif diff:      # "my character" numbers that the game window says are off: say so right there (home 12-27)
            when = _time.strftime('%m/%d %H:%M', _time.localtime((game or {}).get('at', 0)))
            self.kind_lab.configure(text=f'계산값 ≠ 게임 창(F6 {when}): ' + ', '.join(diff[:2])
                                    + (f' 외 {len(diff) - 2}개' if len(diff) > 2 else '') + ' · 장비·트리 확인',
                                    fg=COLORS['warn'])
        else:
            self.kind_lab.configure(text=(ref if stats else '') or ('내 캐릭터 기준' if stats else ''),
                                    fg=COLORS['warn'] if ref else COLORS['good'])
        none_txt = '미계산' if not stats else '-'
        for key, lab in self.tiles.items():
            if key == 'Res':
                rs = [stats.get(k) for k in ('FireResist', 'ColdResist', 'LightningResist')]
                if all(r is not None for r in rs):
                    low = min(rs)
                    # a reference build without gear mods is not "my resists are low": no alarm red there
                    lab.configure(text=' / '.join(f'{r:.0f}' for r in rs) + (' (참고)' if ref else ''),
                                  fg=COLORS['good'] if low >= 75 else (COLORS['warn'] if ref else COLORS['bad']))
                else:
                    lab.configure(text=none_txt, fg=COLORS['dim'])
                continue
            v = stats.get(key)
            lab.configure(text=fmt(v) if v is not None else none_txt,
                          fg=COLORS['gold'] if v is not None else COLORS['dim'])

    # ------------------------------------------------------------ game-like panels
    def _skill_clicked(self, gi, si):
        gem_page = self.state.app.pages.get('젬') if getattr(self.state, 'app', None) else None
        if gem_page is None:
            return
        self.state.app.show('젬')
        g = gem_page._group(gi)
        if g is not None:
            _act, sups = parts(g)
            gem_page._pick(gi, si if si else min(len(sups) + 1, 5))

    def _skill_weapon(self, gi):
        """Chip on a skill: 빌드대로 -> 무기 I -> 무기 II -> 빌드대로. Saved per build; PoB2 then calculates that skill
        with that weapon set's weapons and weapon-set passives."""
        from .. import builds_store, skill_sets
        cur = builds_store.current()
        if not cur or not self.state.target_xml:
            self.state.status('저장된 빌드에서만 스킬 무기 세트를 고를 수 있어요.')
            return
        from ..build import pob_code
        key = pob_code.skill_keys(self.state.target_xml).get(gi)
        if not key:
            self.state.status('이 스킬은 주 젬이 없어서 무기 세트를 고를 수 없어요.')
            return
        now = (getattr(self.state, 'skill_sets', {}) or {}).get(gi)
        nxt = {None: 1, 1: 2, 2: None}[now]
        skill_sets.choose(cur['id'], key, nxt)
        xml = self.state.target_xml
        self.state.set_build(xml, pob_code.summary(xml), from_screen=self.state.tree_from_screen)
        g = self.skills.group(gi)
        name = g.title if g else f'스킬 {gi}'
        self.state.status(f'{name}: ' + ({1: '무기 세트 I로 계산', 2: '무기 세트 II로 계산', None: '빌드에 적힌 무기 세트대로 계산'}[nxt])
                          + (' · 세트 II 무기가 빌드·내 장비에 없으면 무기 없이 계산돼요' if nxt == 2 else ''))
        self.show_summary()
        self.calc(quiet=True)

    def _skill_hover(self, hit):
        if not hit:
            self.skill_hint.configure(text='')
            return
        g = self.skills.group(hit[0])
        if g is None:
            return
        act, sups = parts(g)
        if hit[1] == 0 and act:
            txt = f'{both(act.name)} · 레벨 {act.level}' + ('' if g.enabled else ' (꺼짐)')
        elif 0 < hit[1] <= len(sups):
            x = sups[hit[1] - 1]
            txt = f'보조: {both(x.name)} · 레벨 {x.level}' + ('' if x.enabled else ' (꺼짐)')
        else:
            txt = '빈 보조 칸'
        if g.label and g.label != g.title:
            txt += f' · 메모: {g.label}'
        self.skill_hint.configure(text=txt)

    def _item_clicked(self, slot):
        s = self.state.build
        it = s.items.get(slot) if s else None
        o = self.item_box
        o.clear()
        if it is None:
            o.line(f'{pob_code.SLOT_KO.get(slot, slot)}: 비어 있어요.', 'dim')
            return
        rarity, name = item_name(it.text)
        o.line(f'{pob_code.SLOT_KO.get(slot, slot)}: {name.replace(chr(10), " · ")}', 'bold', 'gold')
        skip = ('Rarity', 'Item Class', 'Implicits', 'Quality', 'LevelReq', 'Sockets', 'Rune')
        lines = [ln for ln in it.text.splitlines()[1:] if ln.strip() and not ln.startswith(skip)]
        for ln in lines[2 if rarity in ('UNIQUE', 'RARE') else 1:]:
            tags = re.findall(r'\{(\w+)[^}]*\}', ln)
            text = re.sub(r'^(\{[^}]*\})+', '', ln).strip()
            if not text or text.startswith(('Item Level', 'Unique ID', 'Variant', 'Selected', 'Has Alt Variant', 'Catalyst')):
                continue
            label = ' (룬)' if 'rune' in tags else (' (인챈트)' if 'enchant' in tags else (' (고유)' if 'implicit' in tags else ''))
            o.line('  ' + moddb.ko_line(text) + label, 'dim' if label else ())

    def _item_removed(self, slot):
        """Right-click on the equipment panel: calculate without that item (slot=None: put all back).
        A preview inside this tab only: the shared working build (gems, passives, other tabs) stays untouched."""
        base = self.state.build_xml
        if not base:
            return
        removed = set() if slot is None else self.doll.removed | {slot}
        if not removed:
            self._preview = None
            self.doll.removed = set()
            self.show_summary()
            self.state.status('뺀 장비를 모두 되돌렸어요.')
            return
        xml = pob_code.without_items(base, removed)
        try:
            summary = pob_code.summary(xml)
        except Exception as exc:                          # noqa: BLE001
            messagebox.showwarning('장비', str(exc), parent=self)
            return
        self._preview = {'xml': xml, 's': summary, 'stats': None, 'base': base, 'error': None}
        self.doll.removed = removed
        self.show_summary()
        names = ', '.join(pob_code.SLOT_KO.get(x, x) for x in sorted(removed))
        self.state.status(f'{names} 빼고 계산 중이에요 (이 화면에서만 보는 미리보기). '
                          '장비 칸 오른쪽 클릭 → "뺀 장비 모두 되돌리기"로 원래대로.')
        self._calc_preview(self._preview)

    def _build_changed(self):
        """Another tab changed the working build (gem, passive, gear): the equipment preview ends, items are back."""
        if self._preview is not None and self._preview['base'] is not self.state.build_xml:
            self.show_summary()

    def _calc_preview(self, pv):
        """One PoB2 run for the preview. The status bar is only written for a run that is still current
        (run_bg gets no state, so a late answer can't overwrite another job's status)."""
        if pv.get('running'):
            return                                        # one run at a time for the same preview
        eng = self.state.engine()
        if eng is None:
            self._preview_fail(pv, '계산 엔진 미연결', pv.get('req', 0))
            return
        pv['req'] = req = pv.get('req', 0) + 1
        pv['running'] = True
        run_bg(self, lambda: eng.evaluate([pv['xml']])[0], lambda res: self._preview_done(pv, res, req),
               fail=lambda exc: self._preview_fail(pv, exc, req))

    def _current(self, pv, req):
        return self._preview is pv and pv.get('req', 0) == req

    def _preview_done(self, pv, res, req=None):
        pv['running'] = False
        if not self._current(pv, pv.get('req', 0) if req is None else req):
            return                                        # put back / another build / newer run: old answer
        if res.get('error'):
            self._preview_fail(pv, res.get('message') or res['error'], req)
            return
        pv['stats'], pv['error'] = res.get('stats') or {}, None
        self.show_summary()
        self.state.status('장비 뺀 미리보기 계산 완료')

    def _preview_fail(self, pv, exc, req=None):
        pv['running'] = False
        if not self._current(pv, pv.get('req', 0) if req is None else req):
            return                                        # late failure: leave the status bar alone
        pv['error'] = str(exc).splitlines()[0][:120] if str(exc) else '알 수 없는 오류'
        self.show_summary()
        self.state.status('장비 뺀 미리보기 계산 실패: ' + pv['error'])

    def next_stage_nodes(self):
        """Passive nodes of the next stage (for the passive-path tab), or None."""
        i = self.stage.current()
        if not self.stage_rows or i < 0 or i + 1 >= len(self.stage_rows):
            return None
        if self.game_builds:
            from ..build import game_build
            xml, _n = game_build.to_pob_xml(self.game_builds[i + 1], self.state.get_tree())
        else:
            spec, _t = self.stage_rows[i + 1]
            xml = pob_code.with_stage(self.base_xml, spec, *pob_code.matching_sets(self.base_xml, spec))
        s = pob_code.summary(xml)
        return self.stage_rows[i + 1][1], s.nodes + s.weapon_nodes

    def stage_click_orders(self):
        """[[node keys in the file's own order] per stage] when game Build Planner files are loaded (the guide
        author's allocation order, user 2026-12-20); [] for PoB builds, which keep no order."""
        if not self.game_builds:
            return []
        ident = self.state.get_tree().ident_to_key
        return [[ident[pid] for pid, _ws, _t in g.passives if pid in ident] for g in self.game_builds]

    def all_stage_nodes(self):
        """[(stage title, passive nodes)] for every stage of the loaded build, earliest first ([] if none)."""
        out = []
        for i, (spec, title) in enumerate(self.stage_rows or []):
            try:
                if self.game_builds:
                    from ..build import game_build
                    xml, _n = game_build.to_pob_xml(self.game_builds[i], self.state.get_tree())
                else:
                    xml = pob_code.with_stage(self.base_xml, spec, *pob_code.matching_sets(self.base_xml, spec))
                s = pob_code.summary(xml)
                out.append((title, s.nodes + s.weapon_nodes))
            except Exception as exc:
                print(f'[tree] stage {i + 1} unread: {str(exc)[:80]}', flush=True)
        return out

    def open_upgrades(self):
        """The loaded build = the target; my registered gear/jewels/gems and read tree = mine (user 2026-12-28)."""
        if not self.state.build_xml:
            messagebox.showinfo('목표 vs 내 것', '먼저 목표로 삼을 빌드를 불러와 주세요.', parent=self)
            return
        from .upgrade_view import open_view
        w = getattr(self, '_upgrades', None)
        if w is not None and w.winfo_exists():
            w.lift()
            w.refresh()
            return
        self._upgrades = open_view(self.winfo_toplevel(), self.state)

    def calc(self, quiet=False):
        pv = self._preview
        if pv is not None and pv['base'] is self.state.build_xml and not quiet:
            if pv.get('running'):
                return                                        # already running: no second run
            pv['stats'], pv['error'] = None, None             # retry the equipment preview
            self.show_summary()
            self.state.status('장비 뺀 미리보기 다시 계산 중...')
            self._calc_preview(pv)
            return
        if not self.state.build_xml:
            if not quiet:
                messagebox.showinfo('빌드', '먼저 빌드를 불러오세요.', parent=self)
            return
        eng = self.state.engine()
        self._quiet_calc = quiet
        fail = (lambda exc: self.state.status(f'자동 계산 실패: {exc}')) if quiet else None
        xml = self.state.build_xml
        run_bg(self, lambda: eng.evaluate([xml])[0], lambda res: self._calc_done(res, xml), fail=fail,
               state=self.state, busy='PoB2로 계산 중... (처음에는 10~20초)')

    def _calc_done(self, res, xml=None):
        if xml is not None and xml is not self.state.build_xml:
            return                                        # the build changed while PoB2 was busy: old answer
        if res.get('error') and getattr(self, '_quiet_calc', False):
            self.state.status('자동 계산 실패: ' + str(res.get('message') or res['error'])[:120])
            return
        if res.get('error'):
            messagebox.showwarning('PoB2', res.get('message') or res['error'], parent=self)
            return
        self.state.build_stats = res
        self.show_summary(res.get('stats'))
        b = self.state.build
        want = (getattr(self.state, 'skill_sets', None) or {}).get(getattr(b, 'main_group', None))
        got = res.get('weapon_set')
        if want and got and want != got:      # PoB2 falls back when the chosen set has no usable weapon
            self.out.line(f'주 스킬을 무기 세트 {"I" if want == 1 else "II"}로 골랐지만 그 세트에 쓸 수 있는 무기가 없어서 '
                          f'PoB2가 세트 {"I" if got == 1 else "II"}로 계산했어요. 그 세트 무기를 내 장비로 등록하면 맞게 계산돼요.',
                          'warn')

    def _engine_box(self, show):
        box = getattr(self, 'eng_box', None)
        if box is None:
            return
        if show and not box.winfo_manager():
            box.pack(fill='x', side='bottom', before=self._eng_before)
        elif not show and box.winfo_manager():
            box.pack_forget()

    def check_engine(self):
        eng = self.state.engine()

        def work():
            return eng.check()
        def ok(s):
            self.state.engine_ok = True
            self.engine_var.set(f'사용 가능: {s} · 위치 {eng.root}')
            self.state.notify()
            self._pob_news(eng)

        def bad(m):
            self.state.engine_ok = False
            self.engine_var.set('사용 불가: ' + m.splitlines()[0])
            self._engine_box(True)                  # needs the player: always in view
            self.state.notify()
        run_bg(self, work, ok, bad)

    def _pob_news(self, eng):
        """After a big game patch PoB2 brings new numbers: say so when GitHub has a newer PoB2 than the one in use.
        One GitHub request a day at most; the answer is kept in settings."""
        import datetime
        st = self.state.settings
        have = eng.version() if hasattr(eng, 'version') else ''

        def show(latest):
            # the button says what pressing it does now (home 2026-12-21: "받기" kept showing on the newest PoB2)
            if pob.newer(latest, have):
                self.pob_btn.configure(text=f'새 버전 받기 ({latest})')
                self._engine_box(True)
            elif latest and have:
                self.pob_btn.configure(text='최신 버전 사용 중 ✓')
                self._engine_box(not self.state.engine_ok)   # working + newest: nothing to do here
            if pob.newer(latest, have):
                self.engine_var.set(self.engine_var.get().split('  ·  새 PoB2')[0]
                                    + f'  ·  새 PoB2 {latest} 나옴 → 오른쪽 "새 버전 받기" (패치 수치 반영)')
                self.state.status(f'새 PoB2 {latest}가 나왔어요. 빌드 탭에서 "새 버전 받기"를 누르면 계산에 반영돼요.')

        today = datetime.date.today().isoformat()
        if st.pob_latest_day == today:
            show(st.pob_latest)
            return

        def got(tag):
            st.pob_latest, st.pob_latest_day = tag, today
            st.save()
            show(tag)
        run_bg(self, pob.latest_tag, got, lambda _m: None)

    def update_engine(self):
        """Download the newest official PoB2, but only when it is newer than the one in use (home 2026-12-21: after
        v0.27.0 was ready the button kept offering it again)."""
        if getattr(self, '_pob_busy', False):
            return
        from .. import paths
        try:
            have = self.state.engine().version()
        except Exception:                          # noqa: BLE001 - no usable engine: any download is newer
            have = ''

        def look():
            return pob.latest_tag()

        def got(tag):
            st = self.state.settings
            st.pob_latest = tag
            st.save()
            if have and not pob.newer(tag, have):
                self._pob_busy = False
                self.engine_var.set(self.engine_var.get().split('  ·  새 PoB2')[0])
                self.pob_btn.configure(text='최신 버전 사용 중 ✓')
                self._engine_box(not self.state.engine_ok)
                messagebox.showinfo('PoB2', f'이미 최신 PoB2 {have}를 쓰고 있어요. 받을 게 없어요.', parent=self)
                return
            if not messagebox.askyesno('PoB2 받기', f'PoB2 {tag}를 GitHub 공식 저장소(PathOfBuildingCommunity/'
                                       f'PathOfBuilding-PoE2)에서 받아 설정 폴더에 넣을까요? (내려받기 약 500MB, 넣은 뒤 약 90MB)'
                                       + (f'\n지금 쓰는 버전: {have}' if have else ''), parent=self):
                self._pob_busy = False
                return

            def work():
                return pob.download(paths.pob_dir(), tag)

            def done(v):
                self._pob_busy = False
                self.state.settings.pob_dir = str(paths.pob_dir())
                self.state.settings.save()
                messagebox.showinfo('PoB2', f'PoB2 {v} 준비 완료', parent=self)
                self.check_engine()

            def fail(m):
                self._pob_busy = False
                messagebox.showerror('PoB2', m, parent=self)
            run_bg(self, work, done, fail, state=self.state, busy='PoB2 받는 중...')

        def no_look(m):
            self._pob_busy = False
            messagebox.showerror('PoB2', 'GitHub에서 최신 버전을 확인하지 못했어요.\n' + str(m)[:200], parent=self)
        self._pob_busy = True
        run_bg(self, look, got, no_look, state=self.state, busy='PoB2 최신 버전 확인 중...')
