"""Atlas tree plans recorded by the player (no official atlas data export exists for POE2 1.0).

How it works:
  1. In the game, open the atlas tree. In the app press "아틀라스 경로 기록".
  2. A see-through window covers the screen. Click two landmark nodes (A, B) you will recognise later,
     then click the nodes you want, in order. Right-click or Esc finishes.
  3. Later, press the overlay hotkey, click A and B again: arrows and numbers are drawn on top of the game.

Coordinates are stored relative to A with B's distance as the unit length, so zoom and pan do not matter.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

from ..paths import user_dir


@dataclass
class AtlasPlan:
    name: str
    anchor_names: list            # ['A 이름', 'B 이름']
    points: list                  # [[x, y], ...] in plan units (A=(0,0), |AB| = 1000)
    labels: list = field(default_factory=list)
    anchor_b: list = field(default_factory=lambda: [1000.0, 0.0])

    def world_anchors(self):
        return [(0.0, 0.0), tuple(self.anchor_b)]


def record(name, anchor_names, a_screen, b_screen, clicks, labels=None) -> AtlasPlan:
    ax, ay = a_screen
    bx, by = b_screen
    dist = math.hypot(bx - ax, by - ay)
    if dist < 40:
        raise ValueError('기준점 A와 B가 너무 가까워요.')
    unit = 1000.0 / dist
    pts = [[(x - ax) * unit, (y - ay) * unit] for x, y in clicks]
    if not pts:
        raise ValueError('찍은 노드가 없어요.')
    return AtlasPlan(name.strip() or '아틀라스 경로', list(anchor_names), pts,
                     list(labels or [str(i) for i in range(1, len(pts) + 1)]),
                     [(bx - ax) * unit, (by - ay) * unit])


def folder() -> Path:
    p = user_dir() / 'atlas'
    p.mkdir(parents=True, exist_ok=True)
    return p


def save(plan: AtlasPlan) -> Path:
    safe = re.sub(r'[^\w가-힣 -]', '_', plan.name)[:60] or 'atlas'
    path = folder() / f'{safe}.json'
    path.write_text(json.dumps(asdict(plan), ensure_ascii=False, indent=1), encoding='utf-8')
    return path


def load_all():
    out = []
    for p in sorted(folder().glob('*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            out.append(AtlasPlan(**d))
        except (ValueError, TypeError):
            continue
    return out
