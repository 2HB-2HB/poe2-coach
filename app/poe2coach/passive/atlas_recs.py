"""Recommended atlas trees (data/atlas_recs.json): node orders per league tree plus multi-choice picks.

Loading one replaces only that tree's part of the plan; other trees keep what the user planned.
"""
from __future__ import annotations

import json
from functools import lru_cache

from .. import paths


@lru_cache(maxsize=1)
def load() -> dict:
    try:
        return json.loads((paths.DATA / 'atlas_recs.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'presets': [], 'choice_presets': []}


def presets() -> list:
    return list(load().get('presets', []))


def preset(pid: str) -> dict | None:
    return next((p for p in presets() if p['id'] == pid), None)


def choice_sets(tree: str) -> list:
    return [c for c in load().get('choice_presets', []) if c['tree'] == tree]


def apply(t, order: list, p: dict) -> list:
    """The take order after loading preset `p`: this tree's nodes are swapped for the preset's order
    (starts and unknown keys left out, anything not linked to the start dropped)."""
    keep = [k for k in order if k in t.nodes and t.nodes[k].tree != p['tree']]
    rec = [k for k in dict.fromkeys(p['order']) if k in t.nodes and k not in t.starts]
    linked = t.connected(rec)
    return keep + [k for k in rec if k in linked]


def overlap(t, order: list, p: dict) -> int:
    """How many nodes the user already planned in the preset's tree."""
    return sum(1 for k in order if k in t.nodes and t.nodes[k].tree == p['tree'])
