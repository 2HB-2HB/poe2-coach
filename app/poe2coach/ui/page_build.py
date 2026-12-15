"""빌드 탭: PoB2 빌드 코드 불러오기, 요약, 계산 엔진 상태와 업데이트."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from ..build import pob_code
from ..engine import pob
from ..passive.tree import CLASS_KO
from .. import datastore
from .common import TextBox, button, run_bg, fmt, FONT_BIG

SHOW_STATS = [('CombinedDPS', '주력 스킬 DPS'), ('TotalEHP', '실질 생존력(EHP)'), ('Life', '생명력'),
              ('EnergyShield', '에너지 보호막'), ('Mana', '마나'), ('Spirit', '정신력'),
              ('FireResist', '화염 저항'), ('ColdResist', '냉기 저항'), ('LightningResist', '번개 저항'),
              ('ChaosResist', '카오스 저항')]


class BuildPage(ttk.Frame):
    title = '빌드'
    icon = 'build'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        ttk.Label(self, text='1. PoB2(Path of Building 2)에서 "내보내기 → 코드 복사"한 빌드 코드를 붙여 넣으세요.',
                  font=FONT_BIG).pack(anchor='w')
        self.code = TextBox(self, height=4, readonly=False)
        self.code.pack(fill='x', pady=4)
        row = ttk.Frame(self)
        row.pack(fill='x')
        button(row, '클립보드에서 붙여넣기', self.paste).pack(side='left')
        button(row, '빌드 불러오기', self.load).pack(side='left', padx=6)
        button(row, '이 빌드로 계산(PoB2)', self.calc).pack(side='left')
        button(row, '게임 빌드 파일(.build) 열기', self.open_game_builds).pack(side='left', padx=6)
        srow = ttk.Frame(self)
        srow.pack(fill='x', pady=(4, 0))
        ttk.Label(srow, text='단계(PoB 세트):').pack(side='left')
        self.stage = ttk.Combobox(srow, width=48, state='readonly')
        self.stage.pack(side='left', padx=4)
        self.stage.bind('<<ComboboxSelected>>', lambda _e: self.pick_stage())
        self.stage_note = tk.StringVar(value='')
        ttk.Label(srow, textvariable=self.stage_note, foreground='#9a978f').pack(side='left', padx=6)
        self.base_xml = None
        self.stage_rows = []
        self.game_builds = []          # when .build files are loaded: one GameBuild per stage
        self.out = TextBox(self, height=18)
        self.out.pack(fill='both', expand=True, pady=8)
        eng = ttk.LabelFrame(self, text='PoB2 계산 엔진', padding=6)
        eng.pack(fill='x')
        self.engine_var = tk.StringVar(value='확인 전')
        ttk.Label(eng, textvariable=self.engine_var).pack(side='left')
        button(eng, '엔진 확인', self.check_engine).pack(side='right')
        button(eng, '공식 최신 버전 받기', self.update_engine).pack(side='right', padx=6)
        if state.settings.last_build_code:
            self.code.set(state.settings.last_build_code)
            self.after(200, lambda: self.load(quiet=True))
        self.after(400, self.check_engine)

    def paste(self):
        try:
            self.code.set(self.clipboard_get())
        except tk.TclError:
            pass

    def load(self, quiet=False):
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
        self.state.set_build(xml, s)
        self.state.settings.last_build_code = self.code.get()
        self.state.settings.save()
        self.show_summary()

    def open_game_builds(self):
        """Load one or more game Build Planner files (e.g. Mobalytics 'Build Planner Export'); each file = one stage."""
        from tkinter import filedialog
        from ..build import game_build
        paths = filedialog.askopenfilenames(parent=self, title='게임 빌드 플래너 파일 고르기 (여러 개 가능)',
                                            filetypes=[('POE2 빌드 플래너', '*.build'), ('모든 파일', '*.*')])
        if paths:
            self.load_game_builds(paths)

    def load_game_builds(self, paths):
        from ..build import game_build
        gbs, bad = [], []
        for p in paths:
            try:
                gbs.append(game_build.load(p))
            except (OSError, ValueError) as exc:
                bad.append(f'{p}: {exc}')
        if bad:
            messagebox.showwarning('빌드 파일', '읽지 못한 파일:\n' + '\n'.join(bad[:5]), parent=self)
        if not gbs:
            return
        gbs.sort(key=lambda g: (g.level_range == (1, 100), g.level_range, g.name))
        try:
            self.state.get_tree()
        except Exception as exc:
            messagebox.showwarning('빌드 파일', f'패시브 트리 데이터를 불러오지 못했어요: {exc}', parent=self)
            return
        self.game_builds = gbs
        self.base_xml = None
        self.stage_rows = [(i, g.stage_title) for i, g in enumerate(gbs, 1)]
        self.stage['values'] = [t for _i, t in self.stage_rows]
        self.stage.current(0)
        self.code.set(f'(게임 빌드 파일 {len(gbs)}개를 불러왔어요: {gbs[0].author or ""})')
        self.state.extra_guides = [game_build.guide_from(gbs)]
        self.pick_stage()

    def pick_stage(self):
        """Guide builds: switch passive tree + matching item set + skill set together, like PoB's dropdowns."""
        if self.game_builds:
            from ..build import game_build
            gb = self.game_builds[self.stage.current()]
            try:
                xml, notes = game_build.to_pob_xml(gb, self.state.get_tree())
            except ValueError as exc:
                messagebox.showwarning('빌드 파일', str(exc), parent=self)
                return
            self.stage_note.set(f'레벨 {pob_code.summary(xml).level}로 계산 · 단계 {len(self.game_builds)}개')
            self.state.set_build(xml, pob_code.summary(xml))
            self.show_summary()
            self.out.line()
            self.out.line('게임 빌드 파일에서 만든 빌드라 아래처럼 계산해요:', 'bold')
            for n in notes:
                self.out.line('  · ' + n, 'dim')
            return
        if not self.base_xml or not self.stage_rows:
            return
        i = self.stage.current()
        spec_index, title = self.stage_rows[i]
        item_set, skill_set = pob_code.matching_sets(self.base_xml, spec_index)
        xml = pob_code.with_stage(self.base_xml, spec_index, item_set, skill_set)
        import re
        nums = [int(n) for n in re.findall(r'\d+', title)[1:]]   # 'Levels 15 to 27' -> [15, 27]
        note = f'장비 세트 {item_set or "-"} · 스킬 세트 {skill_set or "-"}'
        if nums and 1 <= max(nums) <= 100:
            xml = pob_code.with_level(xml, max(nums))
            note += f' · 레벨 {max(nums)}로 계산'
        self.stage_note.set(note)
        self.state.set_build(xml, pob_code.summary(xml))
        self.show_summary()

    def show_summary(self, stats=None):
        s = self.state.build
        o = self.out
        o.clear()
        if not s:
            return
        cls = CLASS_KO.get(s.class_name, s.class_name)
        asc = '' if s.ascendancy in ('', 'None') else s.ascendancy
        o.line(f'{cls} {asc}  레벨 {s.level}', 'big', 'gold')
        o.line(f'주력 스킬: {datastore.ko_name(s.main_skill)} · 패시브 {len(s.nodes)}개 · 트리 버전 {s.tree_version or "?"}')
        if s.tree_version and not s.tree_version.startswith('1_0'):
            o.line(f'※ 이 빌드는 예전 패시브 트리({s.tree_version.replace("_", ".")})로 저장돼 있어요. PoB2 계산은 그 트리로 '
                   '하지만, 패시브 길(게임 화살표)은 1.0 트리 기준이라 일부 노드가 다를 수 있어요. '
                   'PoB2에서 트리를 1.0으로 바꿔 다시 복사하면 가장 정확해요.', 'warn')
        o.line()
        o.line('스킬 그룹', 'bold')
        for g in s.groups:
            mark = '★ ' if g.index == s.main_group else '  '
            gems = ', '.join(datastore.ko_name(x.name) + f' {x.level}' for x in g.gems if x.enabled)
            o.line(f'{mark}{g.index}. {datastore.ko_name(g.title)}: {gems}', 'dim' if not g.enabled else ())
            if g.label and g.label != g.title:
                o.line(f'      메모: {g.label}', 'dim')
        o.line()
        o.line('장비', 'bold')
        for slot, it in s.items.items():
            name = next((ln for ln in it.text.splitlines() if ln and not ln.startswith(('Rarity', 'Item Class'))), '')
            o.line(f'  {pob_code.SLOT_KO.get(slot, slot)}: {datastore.ko_name(name)}')
        stats = stats or (self.state.build_stats or {}).get('stats') or s.stats
        if stats:
            o.line()
            o.line('능력치' + (' (PoB2 계산)' if self.state.build_stats else ' (빌드 파일에 저장된 값)'), 'bold')
            for k, ko in SHOW_STATS:
                if k in stats:
                    o.line(f'  {ko}: {fmt(stats[k])}')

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

    def calc(self):
        if not self.state.build_xml:
            messagebox.showinfo('빌드', '먼저 빌드를 불러오세요.', parent=self)
            return
        eng = self.state.engine()
        run_bg(self, lambda: eng.evaluate([self.state.build_xml])[0], self._calc_done, state=self.state,
               busy='PoB2로 계산 중... (처음에는 10~20초)')

    def _calc_done(self, res):
        if res.get('error'):
            messagebox.showwarning('PoB2', res.get('message') or res['error'], parent=self)
            return
        self.state.build_stats = res
        self.show_summary(res.get('stats'))

    def check_engine(self):
        eng = self.state.engine()

        def work():
            return eng.check()
        run_bg(self, work, lambda s: self.engine_var.set(f'사용 가능: {s} · 위치 {eng.root}'),
               lambda m: self.engine_var.set('사용 불가: ' + m.splitlines()[0]))

    def update_engine(self):
        if not messagebox.askyesno('PoB2 받기', 'GitHub 공식 저장소(PathOfBuildingCommunity/PathOfBuilding-PoE2)에서 '
                                   '최신 버전을 받아 설정 폴더에 넣을까요? (약 30MB)', parent=self):
            return
        from .. import paths

        def work():
            tag = pob.latest_tag()
            return pob.download(paths.pob_dir(), tag)
        def done(v):
            self.state.settings.pob_dir = str(paths.pob_dir())
            self.state.settings.save()
            messagebox.showinfo('PoB2', f'PoB2 {v} 준비 완료', parent=self)
            self.check_engine()
        run_bg(self, work, done, state=self.state, busy='PoB2 받는 중...')
