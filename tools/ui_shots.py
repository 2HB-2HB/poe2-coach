"""Screenshots of every coach screen with sample data, for the GitHub release page (user 2026-12-24: "업데이트
올릴때마다 스크린샷"). Linux + Xvfb only; no game, no account, no network writes.

    xvfb-run -a -s "-screen 0 1280x800x24" python3 tools/ui_shots.py OUT_DIR [APP_DIR]

APP_DIR = an older checkout's app/ folder to take "before" pictures with the same steps. Sample data only: the
test build fixture and made-up gear, a fresh empty user folder, so nothing personal can show up."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

OUT = Path(sys.argv[1])
HERE = Path(__file__).resolve().parents[1]
APP = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else HERE / 'app'
sys.path.insert(0, str(APP))
os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
OUT.mkdir(parents=True, exist_ok=True)
# PoB2 engine: POE2COACH_POB (a PoB2 folder) + POE2COACH_LUAJIT, as for tests/test_engine.py
if os.environ.get('POE2COACH_POB'):
    import json
    ud = Path(os.environ['LOCALAPPDATA']) / 'POE2Coach'
    ud.mkdir(parents=True, exist_ok=True)
    (ud / 'settings.json').write_text(json.dumps({'pob_dir': os.environ['POE2COACH_POB'],
                                                  'luajit': os.environ.get('POE2COACH_LUAJIT', ''),
                                                  'league': 'Conquerors of Wraeclast',
                                                  # the PoB2 in use counts as the newest (no GitHub question)
                                                  'pob_latest': os.environ.get('POE2COACH_POB_TAG', 'v0.26.0'),
                                                  'pob_latest_day': time.strftime('%Y-%m-%d')}),
                                       encoding='utf-8')

# a sample temple board (POE2COACH_SHOT_TEMPLE = a temple.json), so the 바알 사원 tab isn't empty
if os.environ.get('POE2COACH_SHOT_TEMPLE'):
    _ud = Path(os.environ['LOCALAPPDATA']) / 'POE2Coach'
    _ud.mkdir(parents=True, exist_ok=True)
    (_ud / 'temple.json').write_bytes(Path(os.environ['POE2COACH_SHOT_TEMPLE']).read_bytes())

# a sample character-window read (POE2COACH_SHOT_CHARS = a characters.json), shown on the build tab
if os.environ.get('POE2COACH_SHOT_CHARS'):
    _ud = Path(os.environ['LOCALAPPDATA']) / 'POE2Coach'
    _ud.mkdir(parents=True, exist_ok=True)
    (_ud / 'characters.json').write_bytes(Path(os.environ['POE2COACH_SHOT_CHARS']).read_bytes())

import tkinter as tk  # noqa: E402

from poe2coach.ui import updater  # noqa: E402

updater.check_on_start = lambda *a, **k: None          # no "new version" button in the pictures
from poe2coach.ui import app as appmod  # noqa: E402

GEAR = {
    'Helmet': ('Helmets', 'Storm Crown', 'Sorcerous Tiara'),
    'Body Armour': ('Body Armours', 'Grim Shell', 'Rogue Armour'),
    'Gloves': ('Gloves', 'Grim Grasp', 'Vaal Wraps'),
    'Boots': ('Boots', 'Dread Stride', 'Quickslip Shoes'),
    'Belt': ('Belts', 'Rage Cord', 'Long Belt'),
}


def gear_text(cls, name, base):
    return (f'Item Class: {cls}\nRarity: Rare\n{name}\n{base}\n--------\nItem Level: 80\n--------\n'
            '+80 to maximum Life\n+35% to Cold Resistance\n+30% to Fire Resistance\n')


def shot(root, name):
    for _ in range(6):
        root.update()
        time.sleep(0.15)
    subprocess.run(['import', '-window', 'root', '-crop', '1280x800+0+0', str(OUT / f'{name}.png')], check=False)
    print('shot', name, flush=True)


def main():
    root = tk.Tk()
    app = appmod.App(root)
    root.geometry('1280x800+0+0')
    root.update()
    code = (HERE / 'tests' / 'fixtures' / 'deadeye-10div-t15.code').read_text(encoding='utf-8').strip()
    pb = app.pages['빌드']
    try:
        pb.code.set(code)
        pb.load(quiet=True)
    except Exception as exc:                        # noqa: BLE001
        print('build load:', exc)
    if os.environ.get('POE2COACH_SHOT_MINE'):      # tick "이 빌드는 내 캐릭터예요" like a player would
        pb.mine.set(True)
        pb._set_mine()
    try:
        from poe2coach import gear_store
        for slot, (c, n, b) in GEAR.items():
            gear_store.put(slot, gear_text(c, n, b), n)
        if hasattr(app.pages['아이템 평가'], 'reload_gear'):
            app.pages['아이템 평가'].reload_gear()
    except Exception as exc:                        # noqa: BLE001
        print('gear:', exc)
    root.after(0, lambda: None)
    t_end = time.time() + 25                        # let the PoB2 calculation finish
    while time.time() < t_end:
        root.update()
        time.sleep(0.1)
    for i, title in enumerate([] if os.environ.get('POE2COACH_SHOT_SKIP_PAGES') else app.nav.order(), 1):
        try:
            app.show(title)
        except Exception as exc:                    # noqa: BLE001
            print('show', title, exc)
            continue
        if title == '시세':                        # the price list arrives from poe.ninja after the tab opens
            t_end = time.time() + 20
            while time.time() < t_end:
                root.update()
                time.sleep(0.1)
        shot(root, f'{i:02d}_{title.replace(" ", "")}')
    ip = app.pages['아이템 평가']
    app.show('아이템 평가')
    try:
        ip.receive(gear_text('Rings', 'Woe Loop', 'Gold Ring').replace('+35% to Cold', '+20% to Lightning'))
    except Exception as exc:                        # noqa: BLE001
        print('item:', exc)
    shot(root, '99_아이템평가_주운아이템평가')
    if os.environ.get('POE2COACH_SHOT_EXTRA'):       # instil tab by option, craft simulator on rings
        try:
            tp = app.pages['팁']
            app.show('팁')
            tp.nb.select(2)
            if hasattr(tp, '_ins_show'):
                tp.q.set('에너지 보호막')
                tp._ins_show('all')
            else:
                tp.q.set('에너지 보호막')
                tp.ins.redraw()
            shot(root, '97_팁_주입_옵션찾기')
        except Exception as exc:                    # noqa: BLE001
            print('instil:', exc)
        try:
            cp = app.pages['제작 코치']
            app.show('제작 코치')
            cp.set_mode('sim')
            pk = cp._sim.picker
            pk.pick_group('반지' if '반지' in pk.tree else '장신구')
            shot(root, '96_제작_시뮬_반지')
        except Exception as exc:                    # noqa: BLE001
            print('craft:', exc)
    if os.environ.get('POE2COACH_SHOT_CRAFT'):       # a copied item + targets: JSON {"text", "targets": [[g, s, tier, opt]]}
      for _f in os.environ['POE2COACH_SHOT_CRAFT'].split(','):
        try:
            import json as _json
            spec = _json.loads(open(_f, encoding='utf-8').read())
            cp = app.pages['제작 코치']
            app.show('제작 코치')
            cp.set_mode('real')
            cp.receive(spec['text'])
            cp.chosen = {(t[0], t[1]): t[2] for t in spec['targets']}
            if hasattr(cp, 'optional'):
                cp.optional = {(t[0], t[1]) for t in spec['targets'] if len(t) > 3 and t[3]}
            cp.save_targets()
            cp.fill_targets()
            cp.advise()
            rid = os.environ.get('POE2COACH_SHOT_RECIPE')     # show one built-in recipe (by id) for this item
            if rid:
                ids = [r['id'] for r in cp.recipe_list]
                if rid in ids:
                    cp._recipe_user = True
                    cp.recipe_pick.current(ids.index(rid) + 1)
                    cp._recipe_changed()
                    cp.open_secs = set(cp.open_secs) | {'제작법 자세히 (출처·베이스·목표)', '제작법 출처·베이스·목표'}
                    cp.open_secs -= {'아이템 상태'}
                    cp.advise()
                    root.update()
            shot(root, '95_제작코치_' + spec.get('name', '아이템'))
        except Exception as exc:                    # noqa: BLE001
            print('craft item:', exc)
    if os.environ.get('POE2COACH_SHOT_GEM_SEARCH'):   # a gem by search (e.g. a renamed one), all gems listed
        gp = app.pages['젬']
        app.show('젬')
        try:
            gp.fit_only.set(False)
            gp.q.set(os.environ['POE2COACH_SHOT_GEM_SEARCH'])
        except Exception as exc:                    # noqa: BLE001
            print('gem search:', exc)
        shot(root, '98_젬_검색')
    root.destroy()
    os._exit(0)


main()
