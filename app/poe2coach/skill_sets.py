"""Which weapon set each skill of a build is used with (user 2026-12-29 "무기 패시브"): my own choice, kept per
saved build, so PoB2 calculates that skill with that set's weapons and weapon-set passives.

user_dir/skill_weapon_sets.json = {build id: {skill group number: 1 | 2}}. A skill not listed keeps the build's
own setting. Synced with the other PC like the other whole files.
"""
import json

from . import paths

FILE = 'skill_weapon_sets.json'


def _path():
    return paths.user_dir() / FILE


def _read() -> dict:
    try:
        d = json.loads(_path().read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def load(build_id) -> dict:
    """{group index (int): 1 | 2} for this build ({} when nothing chosen)."""
    e = _read().get(str(build_id or ''))
    out = {}
    for k, v in (e or {}).items() if isinstance(e, dict) else ():
        if str(k).isdigit() and v in (1, 2):
            out[int(k)] = v
    return out


def choose(build_id, group, ws):
    """ws 1 / 2 = use this skill with that weapon set; None = back to the build's own setting."""
    if not build_id:
        return
    d = _read()
    e = dict(d.get(str(build_id)) or {})
    if ws in (1, 2):
        e[str(int(group))] = ws
    else:
        e.pop(str(int(group)), None)
    if e:
        d[str(build_id)] = e
    else:
        d.pop(str(build_id), None)
    p = _path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)
