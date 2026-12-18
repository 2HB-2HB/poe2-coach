""""게임 연결 진단": one report that says, for this PC, which in-game parts work.

Static checks read nothing from the game screen or the clipboard: app version, admin rights of the coach and the
game, game window found, hotkeys registered, Windows OCR languages, screen size, league. The display test shows a
card and three route badges over the game for a few seconds and the player answers in the app what they saw.
The report ends with the last in-game lines of log.txt ([hotkey] [read] [card] [overlay]); those lines never hold
clipboard text. Saved to <user dir>/diag.txt so a helper can read one file instead of guessing.
"""
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

from . import VERSION, paths

TAGS = ('[hotkey]', '[read]', '[card]', '[overlay]', '[app]', '[export]', '[perf]')

OCR_LANGS_PS = (
    "$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime];"
    "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }")


def ocr_languages() -> list:
    """Languages Windows OCR can read on this PC (no picture involved)."""
    try:
        r = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', OCR_LANGS_PS],
                           capture_output=True, timeout=20,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln.strip() for ln in r.stdout.decode('utf-8', 'replace').splitlines() if ln.strip()]


def log_tail(path: Path, n=60) -> list:
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    return [_no_screen_text(ln) for ln in lines if ln.startswith(TAGS)][-n:]


def _no_screen_text(line):
    """Older versions logged OCR'd game text ("short lines near mouse: [...]"); never put it in diag.txt."""
    i = line.find('short lines near mouse:')
    return line[:i] + 'short lines near mouse: (생략)' if i >= 0 else line


def verdict(ok, text):
    return ('✔ ' if ok else ('✖ ' if ok is False else '? ')) + text


def static_checks(settings, hotkeys=None, winapi=None) -> list:
    """[(ok True/False/None, text)] for everything that can be checked without the game screen."""
    out = [(None, f'코치 버전 {VERSION} · {datetime.now():%Y-%m-%d %H:%M}')]
    if winapi is None or not winapi.IS_WIN:
        out.append((None, 'Windows가 아니라서 게임 관련 점검은 건너뛰어요.'))
        return out
    me = winapi.is_elevated()
    game_admin = winapi.game_looks_elevated()
    out.append((me or not game_admin, f'코치 관리자 권한: {"예" if me else "아니요"} · 게임이 관리자 권한으로 보임: '
                                      f'{"예" if game_admin else "아니요/모름"}'))
    if game_admin and not me:
        out.append((False, '게임만 관리자 권한이면 Windows가 코치의 단축키·복사 키를 막아요. 설정 맨 위에서 관리자 권한으로 켜 주세요.'))
    ctx = winapi.game_window()
    out.append((None if ctx is None else True,
                '게임 창: ' + (f'찾음 ({ctx[4] - ctx[2]}x{ctx[5] - ctx[3]})' if ctx else '지금 앞에 없음 (게임을 켜 둔 채로 진단하면 더 정확해요)')))
    if hotkeys is not None:
        failed = list(getattr(hotkeys, 'failed', []) or [])
        out.append((not failed, '단축키 등록: ' + ('모두 됨' if not failed else f'안 된 키 {", ".join(failed)}')))
    langs = ocr_languages()
    want = settings.ocr_language
    out.append((want in langs if langs else False,
                f'Windows 글자 인식(OCR): {", ".join(langs) or "없음"} (필요: {want})'))
    out.append((None, f'시세 리그: {settings.league}' + (' (자동)' if getattr(settings, 'league_auto', False) else '')))
    return out


def report(settings, hotkeys=None, winapi=None, display=None, log_path=None) -> str:
    lines = ['POE2 코치 게임 연결 진단', '']
    for ok, text in static_checks(settings, hotkeys, winapi):
        lines.append(verdict(ok, text))
    if display:
        lines.append('')
        lines.append('표시 테스트 (게임 위에 보였는지, 직접 답한 것):')
        for name, seen in display.items():
            lines.append(verdict(seen, f'{name}: {"보임" if seen else ("안 보임" if seen is False else "답 없음")}'))
    lines += ['', '최근 게임 관련 기록 (log.txt, 클립보드 내용은 없음):']
    lines += log_tail(Path(log_path or (paths.user_dir() / 'log.txt'))) or ['(기록 없음)']
    return '\n'.join(lines)


def save(text: str) -> Path:
    p = paths.user_dir() / 'diag.txt'
    p.write_text(text, encoding='utf-8')
    return p
