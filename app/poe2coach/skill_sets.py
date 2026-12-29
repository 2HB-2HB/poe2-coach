"""Which weapon set each skill of a build is used with (user 2026-12-29 "무기 패시브"): my own choice, kept per
saved build, so PoB2 calculates that skill with that set's weapons and weapon-set passives.

user_dir/skill_weapon_sets.json = {build id: {skill key: 1 | 2}}; the key names the skill itself (its main gem,
slot and repeat number, pob_code.skill_keys), not its place in the list, so a stage with the skills in another
order or another build never takes the choice over (review 9e3e310). 2.9.1 saved list numbers: those are ignored
(they can't be told apart safely). A skill not listed keeps the build's own setting. Synced with the other PC.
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
    """{skill key: 1 | 2} for this build ({} when nothing chosen). Old 2.9.1 list numbers are left out."""
    e = _read().get(str(build_id or ''))
    out = {}
    for k, v in (e or {}).items() if isinstance(e, dict) else ():
        if str(k).startswith('g:') and v in (1, 2):
            out[str(k)] = v
    return out


def for_groups(choices: dict, keys: dict) -> dict:
    """{group index: 1 | 2} of the skills in this xml (keys = pob_code.skill_keys) that have a choice."""
    return {gi: choices[k] for gi, k in keys.items() if k in choices}


def choose(build_id, key, ws):
    """key = pob_code.skill_keys key of the skill; ws 1 / 2 = use it with that weapon set; None = the build's own."""
    if not build_id or not str(key or '').startswith('g:'):
        return
    d = _read()
    e = {k: v for k, v in dict(d.get(str(build_id)) or {}).items() if str(k).startswith('g:')}
    if ws in (1, 2):
        e[str(key)] = ws
    else:
        e.pop(str(key), None)
    if e:
        d[str(build_id)] = e
    else:
        d.pop(str(build_id), None)
    p = _path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)
