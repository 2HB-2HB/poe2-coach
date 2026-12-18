"""Start POE2 Coach (used by POE2Coach.exe and the .bat files)."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir(os.path.join(HERE, 'vendor')):     # bundled extras (Pillow for the passive tree picture)
    sys.path.insert(1, os.path.join(HERE, 'vendor'))


def _log_file():
    base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    folder = os.path.join(base, 'POE2Coach')
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, 'log.txt')


if sys.stderr is None or sys.stdout is None:          # pythonw: keep errors in a log file
    try:
        log = open(_log_file(), 'a', encoding='utf-8', buffering=1)
        sys.stderr = sys.stderr or log
        sys.stdout = sys.stdout or log
    except OSError:
        pass

try:
    from poe2coach.ui.app import main
    main()
except Exception:
    traceback.print_exc()
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror('POE2 코치', '시작하지 못했어요. 아래 파일을 보내 주세요:\n' + _log_file())
    except Exception:
        pass
    raise
