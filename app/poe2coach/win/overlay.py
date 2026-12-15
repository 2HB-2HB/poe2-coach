"""See-through windows drawn on top of the game: route arrows/highlights and the atlas recorder.

How lining up works: the game's tree view is zoom + pan only. The player clicks 2-3 named nodes on
our dimmed window (the clicks land on OUR window, never on the game). We fit scale/offset and draw
arrows, numbered circles and highlights. Once drawn the window lets every click pass through to the
game, never takes focus, and hides itself after a few seconds. The "다시 표시" hotkey shows it again
with the same alignment; after moving/zooming the tree, "다시 맞추기" asks for the clicks again.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field

from ..passive import overlay_math
from . import winapi

KEY = '#010203'
GOLD = '#ffc653'
AQUA = '#72ebf5'
GREEN = '#7dff8a'
FONT = 'Malgun Gothic'


@dataclass
class Scene:
    title: str
    anchors: list                                   # [(label, (wx, wy))], 2 or 3
    steps: list                                     # [(label, from_xy | None, to_xy)]
    highlights: list = field(default_factory=list)  # [(label, (wx, wy))] goal nodes
    marker_world: float = 0.0                       # circle radius in world units (0 = fixed pixels)


class RouteOverlay:
    def __init__(self, root: tk.Tk, scene: Scene, seconds=15, on_done=None, on_error=None):
        self.root, self.scene, self.seconds = root, scene, seconds
        self.on_done, self.on_error = on_done, on_error
        self.fit = None
        self.win = None
        self.clicks = []
        self._hide_job = None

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
        w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.win.geometry(f'{w}x{h}+0+0')
        self.canvas = tk.Canvas(self.win, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.win.bind('<Escape>', lambda _e: self.close())

    def calibrate(self):
        """Ask for the anchor clicks (the dimmed window takes these clicks, not the game)."""
        if not winapi.IS_WIN:
            raise RuntimeError('게임 위 표시는 Windows에서만 돼요.')
        self._make_window()
        self.clicks = []
        self.win.attributes('-alpha', 0.45)
        self.canvas.configure(bg='#14141e', cursor='crosshair')
        self.canvas.bind('<Button-1>', self._click)
        self.canvas.bind('<Button-3>', lambda _e: self.close())
        self._ask()
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
        self.win.after(90_000, lambda: self.close() if self.fit is None else None)

    def _ask(self):
        self.canvas.delete('all')
        n = len(self.scene.anchors)
        label = self.scene.anchors[len(self.clicks)][0]
        self.canvas.create_text(30, 26, anchor='nw', fill='white', font=(FONT, 14, 'bold'),
                                text=f'{self.scene.title}: 게임 화면에서 아래 노드의 가운데를 순서대로 눌러 주세요. '
                                     '(이 클릭은 게임에 전달되지 않아요)  Esc/오른쪽 클릭: 취소')
        self.canvas.create_text(30, 60, anchor='nw', fill=GOLD, font=(FONT, 22, 'bold'),
                                text=f'기준 {len(self.clicks) + 1}/{n}: {label}')
        for x, y in self.clicks:
            self.canvas.create_oval(x - 8, y - 8, x + 8, y + 8, outline=AQUA, width=3)

    def _click(self, e):
        self.clicks.append((e.x, e.y))
        if len(self.clicks) < len(self.scene.anchors):
            self._ask()
            return
        try:
            self.fit = overlay_math.fit([p for _, p in self.scene.anchors], self.clicks)
            self.show()
        except (ValueError, RuntimeError, tk.TclError) as exc:
            self.close()
            if self.on_error:
                self.on_error(str(exc))

    # ---------------------------------------------------------- drawing
    def show(self):
        """Draw (or re-draw) with the last alignment. Returns False if not aligned yet."""
        if self.fit is None:
            return False
        if self.win is None or not self.win.winfo_exists():
            self._make_window()
        c = self.canvas
        c.unbind('<Button-1>')
        c.unbind('<Button-3>')
        c.delete('all')
        c.configure(bg=KEY, cursor='')
        self.win.attributes('-alpha', 1.0)
        self.win.attributes('-transparentcolor', KEY)
        self.win.deiconify()
        self.win.update_idletasks()
        if not winapi.make_click_through(self.win):
            self.close()
            raise RuntimeError('클릭 통과 설정을 Windows가 거부해서 표시를 멈췄어요.')
        f = self.fit
        w, h = c.winfo_width(), c.winfo_height()
        off = 0
        r = max(10, min(26, f.scale * self.scene.marker_world)) if self.scene.marker_world else 13
        for label, p in self.scene.highlights:
            x, y = f.to_screen(p)
            if 0 <= x <= w and 0 <= y <= h:
                c.create_oval(x - r - 8, y - r - 8, x + r + 8, y + r + 8, outline=GREEN, width=3, dash=(6, 4))
                c.create_text(x, y + r + 20, text=label, fill=GREEN, font=(FONT, 10, 'bold'))
        for i, (label, a, b) in enumerate(self.scene.steps, 1):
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
        note = f'{self.scene.title} · {self.seconds}초 뒤 숨김 · 트리를 움직였으면 "다시 맞추기"'
        if off:
            note += f' · 화면 밖 {off}개'
        c.create_text(30, 24, anchor='nw', fill=AQUA, text=note, font=(FONT, 13, 'bold'))
        if self._hide_job:
            self.win.after_cancel(self._hide_job)
        self._hide_job = self.win.after(self.seconds * 1000, self.hide)
        if self.on_done:
            self.on_done(self.fit)
        return True

    def hide(self):
        self._hide_job = None
        if self.win is not None:
            try:
                self.win.withdraw()
            except tk.TclError:
                pass

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None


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
        w, h = root.winfo_screenwidth(), root.winfo_screenheight()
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


def passive_scene(tree, class_name, allocated, steps, goals=(), title='패시브 길 안내'):
    """Scene for the next passive steps: each arrow starts at the already-taken neighbour."""
    have = set(tree.reachable_allocated(class_name, allocated))
    out = []
    for key in steps:
        n = tree.nodes[key]
        prev = [m for m in tree.adj.get(key, ()) if m in have and m in tree.nodes]
        prev.sort(key=lambda m: (tree.nodes[m].x - n.x) ** 2 + (tree.nodes[m].y - n.y) ** 2)
        a = (tree.nodes[prev[0]].x, tree.nodes[prev[0]].y) if prev else None
        out.append((n.label, a, (n.x, n.y)))
        have.add(key)
    anchors = [(a.label, (a.x, a.y)) for a in tree.anchors_near(list(steps) + list(goals))]
    hl = [(tree.nodes[g].label, (tree.nodes[g].x, tree.nodes[g].y)) for g in goals if g in tree.nodes]
    return Scene(title, anchors, out, hl, marker_world=60)


def atlas_scene(plan, start=0, count=12):
    pts = plan.points
    steps = []
    for i in range(start, min(len(pts), start + count)):
        a = tuple(pts[i - 1]) if i > 0 else None
        label = plan.labels[i] if i < len(plan.labels) else str(i + 1)
        steps.append((label, a, tuple(pts[i])))
    anchors = [(f'기준 A: {plan.anchor_names[0]}', (0.0, 0.0)),
               (f'기준 B: {plan.anchor_names[1]}', tuple(plan.anchor_b))]
    return Scene(f'아틀라스: {plan.name}', anchors, steps)
