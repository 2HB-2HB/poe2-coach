"""See-through windows drawn on top of the game: route arrows/highlights and the atlas recorder.

How lining up works: the game's tree view is zoom + pan only. The player clicks 2 easy reference points
(class portrait centre, a lit node of their own path) on our dimmed window, then drags the drawn dots onto
the game's nodes (fine tuning) on that same window (the clicks land on OUR window, never on the game). We fit scale/offset and draw
arrows, numbered circles and highlights. Once drawn the window lets every click pass through to the
game, never takes focus, and hides itself after a few seconds. The "다시 표시" hotkey shows it again
with the same alignment; after moving/zooming the tree, "다시 맞추기" reopens fine tuning from there.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field

from ..passive import overlay_math, snap
from . import winapi

KEY = '#010203'
GREY = '#8a8a8a'
GOLD = '#ffc653'
AQUA = '#72ebf5'
GREEN = '#7dff8a'
RED = '#ff5a4e'
FONT = 'Malgun Gothic'


@dataclass
class Scene:
    title: str
    anchors: list                                   # [(label, (wx, wy))] reference points, best first
    steps: list                                     # [(label, from_xy | None, to_xy)]
    highlights: list = field(default_factory=list)  # [(label, (wx, wy))] goal nodes
    marker_world: float = 0.0                       # circle radius in world units (0 = fixed pixels)
    hints: list = field(default_factory=list)       # one Korean "where is it" sentence per anchor
    dots: list = field(default_factory=list)        # [((wx, wy), kind)] for the preview map + fine tuning
    edges: list = field(default_factory=list)       # [((wx, wy), (wx, wy))] taken path lines (preview)
    need: int = 2                                   # clicks needed before fine tuning
    path_samples: list = field(default_factory=list)  # world points on the taken path (screenshot auto align)
    extras: list = field(default_factory=list)      # [(label, (wx, wy))] taken nodes the guide does not have
    trail: list = field(default_factory=list)       # per step: world points along the game's line to it


# key names shown on the overlay (the app fills these in from the settings)
KEYS = {'toggle': 'F9', 'mark': 'F6'}
# what the arrows show (the app fills these in from the settings)
VIEW = {'steps': 3, 'diff': False}

# the route badges (win/markers.py); the app creates them at start-up so their first map never steals focus
BADGES = None

PORTRAIT_R = 1500.0          # world units: the class portrait circle drawn over the tree centre
DOT_COLORS = {'taken': GOLD, 'start': GREEN, 'notable': '#d8d0ff', 'node': AQUA}


class RouteOverlay:
    """Lining up, in two easy steps:
    1) click 2 reference points we can name and show (class portrait centre, a lit node of your own path);
       Space skips one you can't see, a little map shows where each one is;
    2) all nearby tree nodes are drawn as dots on top of the game: drag / arrow keys / wheel until the dots
       sit on the game's nodes, then Enter. The game never receives these clicks or keys.
    """

    def __init__(self, root: tk.Tk, scene: Scene, seconds=15, on_done=None, on_error=None, on_confirm=None,
                 rebuild=None, tree=None, class_name=None, follow=True):
        self.root, self.scene, self.seconds = root, scene, seconds
        self.on_done, self.on_error = on_done, on_error
        self.on_confirm = on_confirm      # set = "read the tree" mode: Enter, then F6 in the game gives the shot
        self.on_wait = None               # called when Enter was pressed and the overlay waits for F6
        self.rebuild = rebuild            # passive route: (taken keys read from the screen) -> new Scene
        self.tree, self.class_name = tree, class_name
        self.follow = False               # 1.0.13: never re-read the screen on a timer (one key press = one read)
        self.track_samples = []
        self.taken = set()
        self.fit = None
        self.win = None
        self.preview = None
        self.clicks = []            # [(anchor_index, (sx, sy))]
        self.ref = 0                # anchor being asked
        self.mode = None            # 'click' | 'tune' | 'shown'
        self._hide_job = None
        self._drag = None
        self._redraw_job = None
        self.note = ''

    # ---------------------------------------------------------- window
    def _make_window(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = tk.Toplevel(self.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        # canvas coordinates = desktop coordinates, also over a game on a monitor right of / below the main one
        w, h = winapi.desk_span(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.win.geometry(f'{w}x{h}+0+0')
        self.canvas = tk.Canvas(self.win, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.win.bind('<Escape>', lambda _e: self.close())

    def _dim(self, alpha):
        self.canvas.configure(bg='#0b0b12')
        self.win.attributes('-alpha', alpha)

    def calibrate(self, reuse=False):
        """Ask for the reference clicks (our dimmed window takes them, not the game).
        reuse=True and an earlier alignment exists -> go straight to fine tuning from it."""
        if not winapi.IS_WIN:
            raise RuntimeError('게임 위 표시는 Windows에서만 돼요.')
        self._make_window()
        self.clicks, self.ref = [], 0
        self._bind_common()
        if reuse and self.fit is not None:
            self._tune()
        else:
            self.mode = 'click'
            self._dim(0.45)
            self.canvas.configure(cursor='crosshair')
            self._ask()
        self.win.deiconify()
        print(f'[overlay] align window placed: {winapi.float_on_top(self.win, takes_keys=True)}', flush=True)
        self.win.lift()
        self.win.focus_force()
        self.win.after(180_000, lambda: self.close() if self.mode in ('click', 'tune') else None)

    def _bind_common(self):
        c = self.canvas
        c.bind('<Button-1>', self._press)
        c.bind('<B1-Motion>', self._motion)
        c.bind('<ButtonRelease-1>', self._release)
        c.bind('<Double-Button-1>', lambda _e: self._confirm() if self.mode == 'tune' else None)
        c.bind('<Button-3>', lambda _e: self._undo() if self.mode == 'click' and self.clicks else self.close())
        c.bind('<MouseWheel>', self._wheel)
        c.bind('<Button-4>', lambda e: self._zoom_at(1.02, e.x, e.y))
        c.bind('<Button-5>', lambda e: self._zoom_at(1 / 1.02, e.x, e.y))
        self._bind_keys(self.win)

    def _bind_keys(self, widget):
        b = widget.bind
        b('<Escape>', lambda _e: self.close())
        b('<space>', lambda _e: self._skip())
        b('<BackSpace>', lambda _e: self._undo())
        b('<Return>', lambda _e: self._confirm())
        b('<KP_Enter>', lambda _e: self._confirm())
        for key, (dx, dy) in {'Left': (-1, 0), 'Right': (1, 0), 'Up': (0, -1), 'Down': (0, 1)}.items():
            b(f'<{key}>', lambda _e, d=(dx, dy): self._nudge(*d))
            b(f'<Shift-{key}>', lambda _e, d=(dx, dy): self._nudge(d[0] * 10, d[1] * 10))
        for key, f in (('plus', 1.005), ('equal', 1.005), ('KP_Add', 1.005), ('minus', 1 / 1.005),
                       ('KP_Subtract', 1 / 1.005)):
            b(f'<{key}>', lambda _e, f=f: self._zoom_at(f))
            b(f'<Shift-{key}>', lambda _e, f=f: self._zoom_at(f ** 6))
        b('<a>', lambda _e: self._auto())
        b('<A>', lambda _e: self._auto())
        b('<r>', lambda _e: self.calibrate())
        b('<R>', lambda _e: self.calibrate())

    # ---------------------------------------------------------- step 1: reference clicks
    def _label(self, i):
        return self.scene.anchors[i][0]

    def _hint(self, i):
        return self.scene.hints[i] if i < len(self.scene.hints) else ''

    def _ask(self):
        c = self.canvas
        c.delete('all')
        if self.ref >= len(self.scene.anchors):
            self._panel(['기준점을 더 고를 수 없어요.',
                         'Esc로 닫고 게임 트리를 조금 움직여서 직업 초상화나 내가 찍은 노드가 보이게 한 뒤 다시 해 주세요.'],
                        GOLD)
            return
        done = len(self.clicks)
        need = self.scene.need
        self._panel([f'{self.scene.title} 맞추기  ({done + 1}/{need}번째 점)',
                     f'눌러 주세요: {self._label(self.ref)}',
                     self._hint(self.ref),
                     '안 보이면 Space = 다른 점으로 · Backspace/오른쪽 클릭 = 방금 점 취소 · Esc = 닫기',
                     '(여기서 누르는 건 게임에 전달되지 않아요. 대충 눌러도 다음 단계에서 미세조정해요)'],
                    GOLD, big=1, ref=self.ref)
        for i, (x, y) in self.clicks:
            c.create_oval(x - 10, y - 10, x + 10, y + 10, outline=GREEN, width=3)
            c.create_text(x + 14, y - 14, anchor='sw', text=self._label(i), fill=GREEN, font=(FONT, 12, 'bold'))

    def _panel(self, lines, color, big=None, ref=None):
        """Instructions (and the little map for reference `ref`) in a solid box of its own, so they stay readable
        over the game. Clicking the box moves it to the other side of the screen."""
        key = (tuple(lines), big, ref, tuple(j for j, _ in self.clicks), getattr(self, '_guide_left', False))
        if self.preview is not None and getattr(self, '_guide_key', None) == key:
            return
        self._show_preview(None)
        self._guide_key = key
        W = 700
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.attributes('-topmost', True)
        frame = tk.Frame(top, bg='#0b0b12', highlightthickness=2, highlightbackground='#8a6d3b')
        frame.pack(fill='both', expand=True)
        for i, t in enumerate(lines):
            if not t:
                continue
            size = 18 if i == big else (15 if i == 0 else 12)
            col = color if i == big else ('white' if i == 0 else '#d6d3cc')
            tk.Label(frame, text=t, bg='#0b0b12', fg=col, font=(FONT, size, 'bold'), justify='left', anchor='w',
                     wraplength=W - 30).pack(fill='x', padx=12, pady=(8 if i == 0 else 2, 0))
        if ref is not None and self.scene.dots and ref < len(self.scene.anchors):
            mw, mh = W - 24, 330
            c = tk.Canvas(frame, width=mw, height=mh, bg='#0b0b12', highlightthickness=0)
            c.pack(padx=12, pady=8)
            draw_preview(c, mw, mh, self.scene, ref, [j for j, _ in self.clicks])
        tk.Label(frame, text='이 상자를 누르면 반대쪽으로 옮겨져요', bg='#0b0b12', fg='#7d786e',
                 font=(FONT, 9)).pack(anchor='e', padx=10, pady=(0, 6))
        top.update_idletasks()
        gl, gt, gr, gb = winapi.game_rect(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        left = getattr(self, '_guide_left', False)          # beside the game's own edge, on its monitor
        top.geometry(f'+{gl + 30 if left else gr - top.winfo_reqwidth() - 30}+{int(gt + (gb - gt) * 0.2)}')

        def flip(_e):
            self._guide_left = not left
            self._guide_key = None
            self._panel(lines, color, big, ref)
        for wdg in [top, frame] + frame.winfo_children():
            wdg.bind('<Button-1>', flip)
        self._bind_keys(top)
        top.update_idletasks()
        print(f'[overlay] guide box placed: {winapi.float_on_top(top, takes_keys=True)}', flush=True)
        self.preview = top
        self.win.after(10, self.win.focus_force)

    def _skip(self):
        if self.mode != 'click':
            return
        self.ref += 1
        self._ask()

    def _undo(self):
        if self.mode != 'click' or not self.clicks:
            return
        i, _ = self.clicks.pop()
        self.ref = i
        self._ask()

    def _press(self, e):
        if self.mode == 'tune':
            self._drag = (e.x, e.y)
            return
        if self.mode != 'click' or self.ref >= len(self.scene.anchors):
            return
        self.clicks.append((self.ref, (e.x, e.y)))
        self.ref += 1
        if len(self.clicks) < self.scene.need:
            self._ask()
            return
        try:
            self.fit = overlay_math.fit([self.scene.anchors[i][1] for i, _ in self.clicks],
                                        [p for _, p in self.clicks], max_error=60.0)
        except ValueError as exc:
            self.clicks.pop()
            self.ref -= 1
            self._ask()
            self.canvas.create_text(30, 30, anchor='nw', fill='#ff8a7a', font=(FONT, 18, 'bold'), text=str(exc))
            return
        self._tune()

    # ---------------------------------------------------------- step 2: fine tuning
    def _tune(self, auto=True):
        self.mode = 'tune'
        self._dim(0.55)
        self.canvas.configure(cursor='fleur')
        self.note = ''
        if auto and (self.scene.path_samples or self.tree is not None):
            self.note = '점을 노드 위에 대충 맞추고 Enter → 게임에서 F6 한 번이면 정확히 맞춰요'
        self._draw_tune()

    def _auto(self):
        """A in the manual align screen. It never reads the screen itself (GGG policy: reads only from the F6 key,
        which checks the game is in front). It tells the player to confirm and press F6 in the game instead."""
        if self.mode != 'tune' or self.win is None:
            return
        self.note = ('자동 맞추기는 Enter로 확정한 다음 게임에서 F6을 누르면 돼요 '
                     '(그때 화면을 한 번 보고 정확히 맞춰요).')
        self._draw_tune()

    def _draw_tune(self):
        self._redraw_job = None
        if self.mode != 'tune' or self.win is None:
            return
        c, f = self.canvas, self.fit
        c.delete('all')
        w, h = self.win.winfo_width() or 2560, self.win.winfo_height() or 1440
        r0 = max(3.0, min(14.0, f.scale * 14))
        for (p, kind) in self.scene.dots:
            x, y = f.to_screen(p)
            if not (-20 <= x <= w + 20 and -20 <= y <= h + 20):
                continue
            if kind == 'portrait':
                rp = PORTRAIT_R * f.scale
                c.create_oval(x - rp, y - rp, x + rp, y + rp, outline=GREEN, width=3, dash=(10, 6))
                c.create_line(x - 12, y, x + 12, y, fill=GREEN, width=3)
                c.create_line(x, y - 12, x, y + 12, fill=GREEN, width=3)
                continue
            r = r0 * (1.7 if kind in ('notable', 'taken') else 1.0) * (2.2 if kind == 'start' else 1.0)
            c.create_oval(x - r, y - r, x + r, y + r, outline=DOT_COLORS.get(kind, AQUA),
                          width=3 if kind in ('taken', 'start') else 2)
        for _label, a, b in self.scene.steps:
            if a is None:
                continue
            ax, ay = f.to_screen(a)
            bx, by = f.to_screen(b)
            c.create_line(ax, ay, bx, by, fill=GOLD, width=2, dash=(6, 4))
        lines = ['거의 다 됐어요! 점들이 게임 노드 위에 딱 겹치게 맞춰 주세요',
                 '마우스로 끌기 또는 방향키(Shift = 크게): 옮기기 · 휠 또는 +/- : 크기',
                 '금색 = 내가 찍은 노드, 초록 = 직업 초상화·시작 노드, 하늘색 = 다른 노드',
                 '다 맞으면 Enter (또는 더블클릭) → 게임에서 F6 = 화면 한 번 보고 정확히 · R = 처음부터 · Esc = 닫기']
        if self.note:
            lines.append(self.note)
        self._panel(lines, GOLD, big=4 if self.note else None)

    def _redraw(self):
        if self._redraw_job is None and self.win is not None:
            self._redraw_job = self.win.after(15, self._draw_tune)

    def _motion(self, e):
        if self.mode == 'tune' and self._drag:
            self.fit = overlay_math.nudge(self.fit, e.x - self._drag[0], e.y - self._drag[1])
            self._drag = (e.x, e.y)
            self._redraw()

    def _release(self, _e):
        self._drag = None

    def _nudge(self, dx, dy):
        if self.mode == 'tune':
            self.fit = overlay_math.nudge(self.fit, dx, dy)
            self._redraw()

    def _wheel(self, e):
        self._zoom_at(1.02 if e.delta > 0 else 1 / 1.02, e.x, e.y)

    def _zoom_at(self, factor, x=None, y=None):
        if self.mode != 'tune':
            return
        if x is None:
            x, y = self.win.winfo_width() / 2, self.win.winfo_height() / 2
        self.fit = overlay_math.zoom(self.fit, factor, x, y)
        self._redraw()

    def _confirm(self):
        """Enter / double-click in the manual align screen. Takes NO screenshot: the read happens on the next F6
        press in the game (app.smart_read -> use_shot / realign), which is the only capture path."""
        if self.mode != 'tune':
            return
        if self.on_confirm is not None:            # "read my tree": wait for F6 in the game
            self.close()
            self.mode = 'waiting'
            if self.on_wait is not None:
                self.on_wait()
            return
        try:
            self.show()
        except (RuntimeError, tk.TclError) as exc:
            self.close()
            if self.on_error:
                self.on_error(str(exc))

    def use_shot(self, shot):
        """The F6 press's one screenshot, while waiting after Enter. Returns True if it was used."""
        if self.mode != 'waiting':
            return False
        self._read_capture(shot)
        return True

    def _show_preview(self, i):
        """Close the instruction box (i is ignored, kept for callers)."""
        if self.preview is not None:
            try:
                self.preview.destroy()
            except tk.TclError:
                pass
            self.preview = None

    def _read_capture(self, shot):
        """shot = the screenshot the F6 press already took (this class never captures by itself)."""
        fit_ = self.fit
        if self.on_confirm is not None:
            self.close()
            self.mode = 'shown'
            self.on_confirm(fit_, shot)
            return
        # passive route: read what is really taken on this one screenshot and rebuild the arrows from it
        if shot and self.tree is not None:
            try:                                   # polish the alignment on the drawn lines first (small search)
                polished = snap.auto_fit(self.tree, fit_, shot, zoom_range=0.04, radius=40)
                if polished is not None:
                    self.fit = polished
            except Exception:
                pass
        self._apply_read(shot)
        try:
            self.show()
        except (RuntimeError, tk.TclError) as exc:
            self.close()
            if self.on_error:
                self.on_error(str(exc))

    # ---------------------------------------------------------- drawing
    def show(self):
        """Show the route with the last alignment. Returns False if not aligned yet.
        Nothing is read from the screen here: after moving the tree the player presses the key once to realign.
        1.0.52: small alpha badges (like the advice card, which is visible in game) instead of a full-screen
        colour-key window (logged "visible" at home but never seen)."""
        if self.fit is None:
            return False
        self.mode = 'shown'
        self._show_preview(None)
        if self.win is not None:
            try:
                self.win.withdraw()                # the alignment screen, if it was up
            except tk.TclError:
                pass
        return self._show_badges()

    def _badges(self):
        global BADGES
        if BADGES is None:
            from .markers import Badges
            BADGES = Badges(self.root)
        return BADGES

    def badge_plan(self, screen):
        from . import markers
        steps = [(label, b) for label, _a, b in self.scene.steps]
        n = max(1, int(VIEW.get('steps') or 3))
        items, off = markers.plan(steps, self.scene.highlights, self.fit.to_screen, screen,
                                  size=max(32, int(48 * self._scale(screen))), max_steps=n)
        k = KEYS
        nxt = self.scene.steps[0][0] if self.scene.steps else ''
        note = (f'다음 노드: {nxt}' if nxt else self.scene.title) + (f' (화면 밖 {off}개)' if off else '')
        note += f'\n트리를 옮기면 {k["mark"]} 다시 맞추기 · {k["toggle"]} 끄기'
        return items, note

    def trail_plan(self, screen, items):
        """Gold dots along the whole route (game lines, curves included), under the numbered badges."""
        from . import markers
        centres = [(bx + s / 2, by + s / 2) for _k, _t, (bx, by) in items
                   for s in (max(32, int(48 * self._scale(screen))),)]
        trail = getattr(self.scene, 'trail', None) or []
        if not trail:
            return []
        return markers.plan_trail(trail, self.fit.to_screen, screen, self._scale(screen), skip=centres)

    @staticmethod
    def _scale(screen):
        return max(0.75, min(2.0, (screen[3] - screen[1]) / 1440))

    def _show_badges(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        ctx = winapi.game_window()
        screen = tuple(ctx[2:6]) if ctx else (0, 0, sw, sh)
        items, note = self.badge_plan(screen)
        self._badges().show(items, note, screen, self._scale(screen), trail=self.trail_plan(screen, items))
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
        self._hide_job = self.root.after(self.seconds * 1000, self.hide)
        if self.on_done:
            self.on_done(self.fit)
        return True

    def _show_full_window(self):
        """The old full-screen drawing, kept only for the A/B/C display test comparison."""
        if self.win is None or not self.win.winfo_exists():
            self._make_window()
        self.mode = 'shown'
        self._show_preview(None)
        c = self.canvas
        for seq in ('<Button-1>', '<B1-Motion>', '<ButtonRelease-1>', '<Double-Button-1>', '<MouseWheel>',
                    '<Button-4>', '<Button-5>', '<Button-3>'):
            c.unbind(seq)
        c.configure(bg=KEY, cursor='')
        self.win.attributes('-alpha', 1.0)
        try:
            self.win.attributes('-transparentcolor', KEY)
        except tk.TclError:
            if winapi.IS_WIN:
                raise
        self.win.deiconify()
        self.win.update_idletasks()
        if not winapi.make_click_through(self.win):
            self.close()
            raise RuntimeError('클릭 통과 설정을 Windows가 거부해서 표시를 멈췄어요.')
        print(f'[overlay] arrows placed: {winapi.float_on_top(self.win)}', flush=True)
        self._draw_shown()
        if self._hide_job:
            self.win.after_cancel(self._hide_job)
            self._hide_job = None
        self._hide_job = self.win.after(self.seconds * 1000, self.hide)
        if self.on_done:
            self.on_done(self.fit)
        return True

    def _draw_shown(self):
        c, f = self.canvas, self.fit
        c.delete('all')
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:                       # not laid out yet: use the window's own size
            w, h = winapi.desk_span(self.win.winfo_screenwidth(), self.win.winfo_screenheight())
        print(f'[overlay] draw: canvas {c.winfo_width()}x{c.winfo_height()} (using {w}x{h}), '
              f'{len(self.scene.steps)} steps', flush=True)
        off = 0
        r = max(10, min(26, f.scale * self.scene.marker_world)) if self.scene.marker_world else 13
        if VIEW.get('diff'):                       # off by default: the gold route comes first
            for label, p in self.scene.extras:
                x, y = f.to_screen(p)
                if 0 <= x <= w and 0 <= y <= h:
                    rr = r * 0.7
                    c.create_line(x - rr, y - rr, x + rr, y + rr, fill=GREY, width=2)
                    c.create_line(x - rr, y + rr, x + rr, y - rr, fill=GREY, width=2)
        for label, p in self.scene.highlights:
            x, y = f.to_screen(p)
            if 0 <= x <= w and 0 <= y <= h:
                c.create_oval(x - r - 8, y - r - 8, x + r + 8, y + r + 8, outline=GREEN, width=3, dash=(6, 4))
                c.create_text(x, y + r + 20, text=label, fill=GREEN, font=(FONT, 10, 'bold'))
        for i, (label, a, b) in enumerate(self.scene.steps[:max(1, int(VIEW.get('steps') or 3))], 1):
            bx, by = f.to_screen(b)
            if not (0 <= bx <= w and 0 <= by <= h):
                off += 1
                continue
            if a is not None:
                ax, ay = f.to_screen(a)
                c.create_line(ax, ay, bx, by, fill='#26212a', width=9, arrow='last')
                c.create_line(ax, ay, bx, by, fill=GOLD, width=4, arrow='last', arrowshape=(12, 16, 6))
            c.create_oval(bx - r, by - r, bx + r, by + r, outline=GOLD, width=4, fill='#221b26')
            c.create_text(bx, by, text=str(i), fill='white', font=('Segoe UI', 10, 'bold'))
        k = KEYS
        nxt = self.scene.steps[0][0] if self.scene.steps else ''
        note = (f'다음 노드: {nxt}' if nxt else self.scene.title) + (f' (화면 밖 {off}개)' if off else '')
        note += f'\n트리를 옮겼으면 {k["mark"]} 다시 맞추기 · {k["toggle"]} 끄기'
        if VIEW.get('diff') and self.scene.extras:
            note += f' · 회색 X = 가이드와 다름 {len(self.scene.extras)}개'
        c.create_text(30, 24, anchor='nw', fill=AQUA, text=note, font=(FONT, 13, 'bold'))

    # ---------------------------------------------------------- lining up again after the tree moved
    def realign(self, shot):
        """The player moved/zoomed the tree and pressed the key once: `shot` is that press's one screenshot
        (taken by the caller with this overlay hidden). Find the tree again from the last alignment, re-read what
        is taken, redraw. Returns True, or False when it is not sure (the caller then asks to mark nodes again)."""
        if self.fit is None or self.tree is None or not shot:
            return False
        samples = list(self.track_samples) or list(self.scene.path_samples)
        fit_ = snap.relocate(self.tree, self.fit, samples, shot)
        if fit_ is None:
            return False
        self.fit = fit_
        self._apply_read(shot)
        return self.show()

    def _apply_read(self, shot):
        """Taken nodes from this screenshot -> rebuild the arrows (no new screen read)."""
        if not (shot and self.rebuild and self.tree is not None):
            return
        try:
            taken, better = snap.read_tree(self.tree, self.class_name, self.fit, shot, known=self.taken, rounds=4)
            if taken:
                visible = snap.visible_nodes(self.tree, better, shot[0], shot[1], box=snap.game_box(shot))
                scene = self.rebuild(taken, visible)
                if scene is not None:              # None = the page refused this read (build changed): keep all
                    self.fit, self.scene = better, scene
        except Exception:
            pass
        have = set(self.taken) | {self.tree.start_of(self.class_name)}
        self.track_samples = snap.straight_edge_samples(self.tree, have) if self.taken else \
            list(self.scene.path_samples)

    def is_up(self):
        """Something of this overlay is on screen right now (route badges, or the alignment screens)."""
        if self.mode == 'shown' and BADGES is not None and BADGES.shown:
            return True
        try:
            return self.win is not None and self.win.winfo_exists() and self.win.state() == 'normal'
        except tk.TclError:
            return False

    def hide(self):
        self._hide_job = None
        if BADGES is not None:
            BADGES.hide()
        if self.win is not None:
            try:
                self.win.withdraw()
            except tk.TclError:
                pass

    def close(self):
        self._show_preview(None)
        if BADGES is not None and self.mode == 'shown':
            BADGES.hide()
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None
        if self.mode != 'shown':
            self.mode = None


def draw_preview(c, W, H, scene, i, done=()):
    """Little map: the tree around reference i, its name ringed, the taken path in gold."""
    label, focus = scene.anchors[i]
    pts = [p for p, k in scene.dots if k in ('taken', 'start', 'portrait')] + [p for _, p in scene.anchors[:1]]
    x0, y0, x1, y1 = overlay_math.view_box(pts, focus)
    k = min((W - 20) / (x1 - x0), (H - 60) / (y1 - y0))
    ox, oy = 10 + ((W - 20) - k * (x1 - x0)) / 2, 50 + ((H - 60) - k * (y1 - y0)) / 2

    def sc(p):
        return ox + (p[0] - x0) * k, oy + (p[1] - y0) * k
    c.create_text(W / 2, 8, anchor='n', fill='white', font=(FONT, 12, 'bold'),
                  text='지도: 하늘색 동그라미가 누를 곳 (금색 = 내가 찍은 길)')
    for a, b in scene.edges:
        (ax, ay), (bx, by) = sc(a), sc(b)
        c.create_line(ax, ay, bx, by, fill='#b08a3c', width=2)
    for p, kind in scene.dots:
        if not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
            continue
        x, y = sc(p)
        if kind == 'portrait':
            rp = PORTRAIT_R * k
            c.create_oval(x - rp, y - rp, x + rp, y + rp, outline=GREEN, width=2, fill='#16261c')
            if focus != (0.0, 0.0):
                c.create_text(x, y, text='직업\n초상화', fill=GREEN, font=(FONT, 9, 'bold'), justify='center')
        elif kind == 'start':
            c.create_oval(x - 6, y - 6, x + 6, y + 6, outline=GREEN, width=2)
        elif kind == 'taken':
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=GOLD, outline='')
        elif kind == 'notable':
            c.create_oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, fill='#8c87a8', outline='')
        else:
            c.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5, fill='#4a4f63', outline='')
    for j in done:
        x, y = sc(scene.anchors[j][1])
        c.create_text(x, y - 14, text='✔', fill=GREEN, font=(FONT, 12, 'bold'))
    x, y = sc(focus)
    c.create_oval(x - 14, y - 14, x + 14, y + 14, outline=AQUA, width=4)
    c.create_line(x + 14, y - 14, x + 34, y - 30, fill=AQUA, width=2)
    tx = min(max(x + 36, 60), W - 60)
    c.create_text(tx, max(y - 32, 56), anchor='s', fill=AQUA, font=(FONT, 12, 'bold'), text=label)


class AtlasRecorder:
    """Record an atlas route: click A, B (landmarks), then the nodes in order. Right-click/Enter = done.

    The window is dimmed and takes the clicks itself; the game receives nothing.
    """

    def __init__(self, root, on_finish):
        if not winapi.IS_WIN:
            raise RuntimeError('아틀라스 기록은 Windows에서만 돼요.')
        self.root, self.on_finish = root, on_finish
        self.a = self.b = None
        self.points = []
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        self.win.attributes('-alpha', 0.40)
        w, h = winapi.desk_span(root.winfo_screenwidth(), root.winfo_screenheight())
        self.win.geometry(f'{w}x{h}+0+0')
        self.c = tk.Canvas(self.win, bg='#14141e', highlightthickness=0, cursor='crosshair')
        self.c.pack(fill='both', expand=True)
        self.c.bind('<Button-1>', self._click)
        self.c.bind('<Button-3>', lambda _e: self._finish())
        self.win.bind('<Return>', lambda _e: self._finish())
        self.win.bind('<Escape>', lambda _e: self._cancel())
        self.win.bind('<BackSpace>', lambda _e: self._undo())
        self._draw()
        self.win.focus_force()

    def _draw(self):
        c = self.c
        c.delete('all')
        if self.a is None:
            msg = '1단계: 나중에도 알아볼 수 있는 기준 노드 A를 누르세요 (예: 가운데 큰 노드)'
        elif self.b is None:
            msg = '2단계: A에서 멀리 떨어진 기준 노드 B를 누르세요'
        else:
            msg = f'3단계: 찍을 노드를 순서대로 누르세요 ({len(self.points)}개). 끝: 오른쪽 클릭/Enter · 되돌리기: Backspace'
        c.create_text(30, 26, anchor='nw', fill='white', font=(FONT, 15, 'bold'),
                      text='아틀라스 경로 기록 (이 클릭은 게임에 전달되지 않아요) · Esc 취소')
        c.create_text(30, 60, anchor='nw', fill=GOLD, font=(FONT, 18, 'bold'), text=msg)
        for label, p in (('A', self.a), ('B', self.b)):
            if p:
                c.create_rectangle(p[0] - 9, p[1] - 9, p[0] + 9, p[1] + 9, outline=AQUA, width=3)
                c.create_text(p[0], p[1] - 20, text=label, fill=AQUA, font=(FONT, 12, 'bold'))
        for i, p in enumerate(self.points, 1):
            c.create_oval(p[0] - 12, p[1] - 12, p[0] + 12, p[1] + 12, outline=GOLD, width=3)
            c.create_text(p[0], p[1], text=str(i), fill='white', font=('Segoe UI', 10, 'bold'))

    def _click(self, e):
        if self.a is None:
            self.a = (e.x, e.y)
        elif self.b is None:
            self.b = (e.x, e.y)
        else:
            self.points.append((e.x, e.y))
        self._draw()

    def _undo(self):
        if self.points:
            self.points.pop()
        elif self.b:
            self.b = None
        else:
            self.a = None
        self._draw()

    def _cancel(self):
        self.win.destroy()
        self.on_finish(None)

    def _finish(self):
        data = (self.a, self.b, list(self.points)) if self.a and self.b and self.points else None
        self.win.destroy()
        self.on_finish(data)


def passive_scene(tree, class_name, allocated, steps, goals=(), title='패시브 길 안내', extras=()):
    """Scene for the next passive steps: each arrow starts at the already-taken neighbour."""
    have = set(tree.reachable_allocated(class_name, allocated))
    taken = set(have)
    out = []
    trail = []
    from ..passive.tree import edge_points
    for key in steps:
        n = tree.nodes[key]
        prev = [m for m in tree.adj.get(key, ()) if m in have and m in tree.nodes]
        prev.sort(key=lambda m: (tree.nodes[m].x - n.x) ** 2 + (tree.nodes[m].y - n.y) ** 2)
        a = (tree.nodes[prev[0]].x, tree.nodes[prev[0]].y) if prev else None
        out.append((n.label, a, (n.x, n.y)))
        trail.append(edge_points(tree, prev[0], key) if prev else [(n.x, n.y)])
        have.add(key)
    have = taken
    refs = tree.calibration_refs(class_name, allocated, list(steps) + list(goals))
    anchors = [(r['label'], r['xy']) for r in refs]
    hints = [r['hint'] for r in refs]
    hl = [(tree.nodes[g].label, (tree.nodes[g].x, tree.nodes[g].y)) for g in goals if g in tree.nodes]
    pts = [tree.nodes[k] for k in list(have) + list(steps) if k in tree.nodes]
    cx = sum(n.x for n in pts) / len(pts)
    cy = sum(n.y for n in pts) / len(pts)
    radius = max(9000.0, max(max(abs(n.x - cx), abs(n.y - cy)) for n in pts) + 2500)
    dots = [((0.0, 0.0), 'portrait')] + [d for d in tree.dots_near(have, (cx, cy), radius)
                                         if d[0][0] ** 2 + d[0][1] ** 2 > (PORTRAIT_R * 0.9) ** 2]
    edges = tree.taken_edges(have)
    samples = snap.straight_edge_samples(tree, have)
    ex = [(tree.nodes[k].label, (tree.nodes[k].x, tree.nodes[k].y)) for k in extras if k in tree.nodes]
    return Scene(title, anchors, out, hl, marker_world=60, hints=hints, dots=dots, edges=edges,
                 path_samples=samples, extras=ex, trail=trail)


def atlas_scene(plan, start=0, count=12):
    pts = plan.points
    steps = []
    for i in range(start, min(len(pts), start + count)):
        a = tuple(pts[i - 1]) if i > 0 else None
        label = plan.labels[i] if i < len(plan.labels) else str(i + 1)
        steps.append((label, a, tuple(pts[i])))
    anchors = [(f'기준 A: {plan.anchor_names[0]}', (0.0, 0.0)),
               (f'기준 B: {plan.anchor_names[1]}', tuple(plan.anchor_b))]
    hints = ['처음 기록할 때 A로 찍은 곳이에요.', '처음 기록할 때 B로 찍은 곳이에요.']
    dots = [((0.0, 0.0), 'start'), (tuple(plan.anchor_b), 'start')] + [(tuple(p), 'taken') for p in pts]
    edges = [(tuple(pts[i - 1]), tuple(pts[i])) for i in range(1, len(pts))]
    return Scene(f'아틀라스: {plan.name}', anchors, steps, hints=hints, dots=dots, edges=edges)


def read_scene(tree, class_name, known=(), title='내 트리 읽기'):
    """Scene for reading the tree: reference points + every tree node as dots (no route)."""
    known = [k for k in known if k in tree.nodes]
    refs = tree.calibration_refs(class_name, known, [])
    dots = [((0.0, 0.0), 'portrait')] + [d for d in tree.dots_near(set(known), (0.0, 0.0), 30000)
                                         if d[0][0] ** 2 + d[0][1] ** 2 > (PORTRAIT_R * 0.9) ** 2]
    have = set(known) | {tree.start_of(class_name)}
    return Scene(title, [(r['label'], r['xy']) for r in refs], [], [], hints=[r['hint'] for r in refs], dots=dots,
                 edges=tree.taken_edges(have), path_samples=snap.straight_edge_samples(tree, have) if known else [])


def display_test(root, on_done=None):
    """Which kind of on-top window does Windows show over the game? Three test windows, 4 s each, no screen read:
    A = full-screen colour-key window (how the arrows are drawn), B = small colour-key window,
    C = small solid window made the same way as the cards (which are known to show). The player says what they saw."""
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    plan = [('A', True, (0, 0, sw, sh)), ('B', True, (sw // 2 - 450, sh // 2 - 220, 900, 440)),
            ('C', False, (sw // 2 - 450, sh // 2 - 220, 900, 440))]

    def run(i):
        if i >= len(plan):
            if on_done:
                on_done()
            return
        name, colour_key, (x, y, w, h) = plan[i]
        win = tk.Toplevel(root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        win.geometry(f'{w}x{h}+{x}+{y}')
        c = tk.Canvas(win, highlightthickness=0, bg=KEY if colour_key else '#141820')
        c.pack(fill='both', expand=True)
        cx, cy = (sw // 2 - x, sh // 2 - y)
        c.create_rectangle(cx - 420, cy - 200, cx + 420, cy + 200, outline='#ff4040', width=8)
        c.create_text(cx, cy - 40, text=name, fill=GOLD, font=(FONT, 120, 'bold'))
        c.create_text(cx, cy + 120, text=f'게임 위 표시 테스트 {name} ({i + 1}/3) · 보이면 글자를 알려 주세요',
                      fill=AQUA, font=(FONT, 18, 'bold'))
        if colour_key:
            win.attributes('-alpha', 1.0)
            try:
                win.attributes('-transparentcolor', KEY)
            except tk.TclError:
                pass
        win.deiconify()
        win.update_idletasks()
        winapi.make_click_through(win)
        diag = winapi.float_on_top(win, x, y, w, h, alpha=None if colour_key else 0.94)
        print(f'[overlay] test {name}: {diag}', flush=True)

        def next_one():
            try:
                win.destroy()
            except tk.TclError:
                pass
            run(i + 1)
        root.after(4000, next_one)
    run(0)
