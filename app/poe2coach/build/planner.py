"""Export a plan as the game's own Build Planner file (*.build, GGG format v1, experimental).

The game shows the planned passives in its passive tree and the gem hints in the gem window,
which is the official, fully allowed way to see a plan inside the game.
Docs: https://www.pathofexile.com/developer/docs/game#buildplanner
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ID = re.compile(r'^[A-Za-z0-9_]+$')
GEM = re.compile(r'^Metadata/Items/Gems?/(Skill|Support)Gem[A-Za-z0-9_]+$')


def ascendancy_id(tree, ascendancy):
    """The game's internal ascendancy id (e.g. 'Ranger1') for a PoB name like 'Deadeye'.
    The game refuses the whole file for an id it does not know ("Unrecognised ascendancy 'Deadeye'"),
    so an unknown name is left out rather than written."""
    if not ascendancy:
        return None
    want = str(ascendancy).strip().lower()
    for c in getattr(tree, 'raw_classes', None) or []:
        for a in c.get('ascendancies') or []:
            if want in (str(a.get('id') or '').lower(), str(a.get('name') or '').lower()):
                return a.get('id') or None
    return None


def make(name, tree, allocated, next_steps, groups=(), level_range=None, ascendancy=None):
    """allocated / next_steps: node keys of `tree`; groups: build.pob_code.SkillGroup list."""
    if not name or not name.strip():
        raise ValueError('빌드 이름을 입력하세요.')
    # the game's planner list showed "???" for our Korean name (its list font may lack Hangul): keep the name
    # and author in plain ASCII, like the game's own exports; Korean stays in the per-node hints only
    ascii_name = re.sub(r'[^\x20-\x7e]+', ' ', name).strip()
    ascii_name = re.sub(r'\s{2,}', ' ', ascii_name).strip(' -') or 'POE2 Coach plan'
    out = {'name': ascii_name[:120], 'author': 'POE2 Coach'}
    asc = ascendancy_id(tree, ascendancy)
    if asc:
        out['ascendancy'] = asc
    passives = []
    used = set()
    for is_next, keys in ((False, allocated), (True, next_steps)):
        for i, key in enumerate(dict.fromkeys(str(k) for k in keys), 1):
            node = tree.nodes.get(key)
            if not node or not node.ident or not ID.match(node.ident) or node.ident in used:
                continue
            used.add(node.ident)
            if is_next:
                entry = {'id': node.ident, 'additional_text': f'<yellow>{{추천 순서 {i}}}</yellow> {node.label}'}
                if level_range:
                    entry['level_interval'] = list(level_range)
                passives.append(entry)
            else:
                passives.append({'id': node.ident})     # same shape as the game's own export
    if passives:
        out['passives'] = passives
    skills = []
    for g in groups:
        actives = [x for x in g.gems if not x.support and x.enabled and GEM.match(x.gem_id or '')]
        supports = [x for x in g.gems if x.support and x.enabled and GEM.match(x.gem_id or '')]
        for a in actives[:1]:
            entry = {'id': a.gem_id}
            if supports:
                entry['support_skills'] = [{'id': s.gem_id, 'additional_text': s.name} for s in supports]
            skills.append(entry)
    if skills:
        out['skills'] = skills
    if 'passives' not in out and 'skills' not in out:
        raise ValueError('내보낼 패시브나 젬이 없어요.')
    return out


OLD_AUTHOR = 'POE2 코치'      # exports before 1.0.44: Korean name + 'Deadeye'-style ascendancy -> the game lists them as ???


def remove_old_exports(folder: Path) -> list:
    """Delete only our own broken exports from before 1.0.44 (author 'POE2 코치'). Never touches other files."""
    gone = []
    for p in folder.glob('*.build'):
        try:
            d = json.loads(p.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get('author') == OLD_AUTHOR:
            try:
                p.unlink()
                gone.append(p.name)
            except OSError:
                pass
    return gone


def write(build: dict, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    gone = remove_old_exports(folder)
    if gone:
        print(f'[export] removed {len(gone)} old coach export(s) the game could not read', flush=True)
    safe = re.sub(r'[^\w가-힣 -]', '_', build['name'])[:60] or 'poe2coach'
    path = folder / f'{safe}.build'
    path.write_text(json.dumps(build, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'[export] wrote {path.name}: {len(build.get("passives") or [])} passives, '
          f'{len(build.get("skills") or [])} skills, ascendancy {build.get("ascendancy")}', flush=True)
    return path
