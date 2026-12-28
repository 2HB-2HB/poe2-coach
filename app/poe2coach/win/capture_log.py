"""F6 records (idea from ePOE's public guide, no code): the ONE picture a key press already took is kept with what
the coach read from it (F7/F10: the copied item text, no picture), so a wrong read can be looked at later ("마지막 F6 보기") or sent as a bug report.

Nothing here reads the screen: it only stores the picture grab() returned for this press. Files stay on this PC in
user_dir/captures/<kind>/ (kind = passive | reward | other), newest 20 per kind, as <stamp>.png (or .bmp when
Pillow is missing) + <stamp>.json. The JSON holds the read lines and matches; log.txt never gets them.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .. import paths

KEEP = 20
KINDS = ('passive', 'reward', 'item', 'other')


def folder(kind=None) -> Path:
    p = paths.user_dir() / 'captures'
    return p / kind if kind else p


def _save_picture(shot, path: Path) -> Path:
    W, H, data = shot
    try:
        from PIL import Image
        im = Image.frombuffer('RGBA', (W, H), bytes(data), 'raw', 'BGRA', 0, 1).convert('RGB')
        out = path.with_suffix('.png')
        im.save(out, compress_level=1)
        return out
    except ImportError:
        from .winapi import bmp_bytes
        out = path.with_suffix('.bmp')
        out.write_bytes(bmp_bytes(shot, (0, 0, W, H)))
        return out


def _trim(kind):
    files = sorted(folder(kind).glob('*.json'))
    for j in files[:-KEEP]:
        for f in (j, j.with_suffix('.png'), j.with_suffix('.bmp')):
            try:
                f.unlink()
            except OSError:
                pass


class Record:
    """One F6 press. add(...) merges facts into the JSON (small, rewritten each time); the picture is written once
    on a background thread so the press itself stays fast."""

    def __init__(self, shot, ctx, kind='other'):
        self.kind = kind if kind in KINDS else 'other'
        self.stamp = time.strftime('%Y%m%d-%H%M%S') + f'-{int(time.time() * 1000) % 1000:03d}'
        from .. import VERSION
        now = time.time()
        self.data = {'time': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now)) + f'.{int(now * 1000) % 1000:03d}',
                     'kind': self.kind, 'app_version': VERSION}
        if ctx:
            self.data['mouse'] = list(ctx[:2])
            self.data['window'] = list(ctx[2:6])
        if shot:
            self.data['size'] = [shot[0], shot[1]]
        self.path = None
        self._shot = shot
        self._lock = threading.Lock()

    def _base(self):
        d = folder(self.kind)
        d.mkdir(parents=True, exist_ok=True)
        return d / self.stamp

    def set_kind(self, kind):
        """Which folder the record goes to. Also after save(): the files move (a tree read is often known only
        after the picture was already kept, home 2026-12-28 "captures\\passive" empty)."""
        if kind not in KINDS:
            return
        with self._lock:
            if kind == self.kind:
                return
            old_kind, self.kind = self.kind, kind
            self.data['kind'] = kind
            if self.path is None:
                return                             # save() not finished: it writes into the new folder
            new = folder(kind)
            new.mkdir(parents=True, exist_ok=True)
            for ext in ('.json', '.png', '.bmp'):
                f = self.path.with_suffix(ext)
                if f.exists():
                    try:
                        f.replace(new / f.name)
                    except OSError:
                        pass
            self.path = new / self.path.name
            self._write_json()
        _trim(kind)
        print(f'[capture] {self.stamp} moved {old_kind} -> {kind}', flush=True)

    def add(self, **facts):
        with self._lock:
            self.data.update(facts)
            if self.path is not None:
                self._write_json()

    def _write_json(self):
        try:
            self.path.with_suffix('.json').write_text(json.dumps(self.data, ensure_ascii=False, indent=1,
                                                                 default=str), encoding='utf-8')
        except OSError:
            pass

    def save(self):
        """Write picture + JSON (background thread). Later add() calls keep updating the JSON."""
        shot, self._shot = self._shot, None

        def work():
            pic = None
            with self._lock:
                base = self._base()                # kind as it is now (set_kind may still change it)
            if shot:
                try:
                    pic = _save_picture(shot, base)
                except Exception as exc:              # a record must never break F6
                    print('[capture] picture not saved:', type(exc).__name__, flush=True)
            with self._lock:
                if base.parent != folder(self.kind):  # set_kind came while the picture was written
                    new = folder(self.kind)
                    new.mkdir(parents=True, exist_ok=True)
                    if pic:
                        try:
                            pic = pic.replace(new / pic.name)
                        except OSError:
                            pass
                    base = new / base.name
                self.path = base
                if pic:
                    self.data['picture'] = pic.name
                self._write_json()
            _trim(base.parent.name)
            # one line per press for side-by-side tests: time + file name only, never what was read
            print(f'[capture] {self.data["time"][11:]} {self.kind}/{self.stamp}.json'
                  + (f' + {pic.name}' if pic else ''), flush=True)
        threading.Thread(target=work, daemon=True).start()


def latest(kind=None):
    """(json path, data) of the newest record (of a kind, or of all kinds); None when there is none."""
    kinds = [kind] if kind else list(KINDS)
    files = [f for k in kinds for f in folder(k).glob('*.json')] if folder().exists() else []
    if not files:
        return None
    f = max(files, key=lambda p: p.name)
    try:
        return f, json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def picture_of(json_path: Path):
    for ext in ('.png', '.bmp'):
        p = json_path.with_suffix(ext)
        if p.exists():
            return p
    return None
