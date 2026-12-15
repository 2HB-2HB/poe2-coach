"""Where POE2 Coach keeps its files."""
import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
DATA = PACKAGE / 'data'


def user_dir() -> Path:
    base = os.environ.get('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')
    path = Path(base) / 'POE2Coach'
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_file() -> Path:
    return user_dir() / 'settings.json'


def pob_dir() -> Path:
    return user_dir() / 'pob2'


def tree_file() -> Path:
    return user_dir() / 'tree-1.0.0.json'


def build_planner_dir() -> Path:
    """The game's BuildPlanner folder (Windows default)."""
    docs = Path.home() / 'Documents'
    return docs / 'My Games' / 'Path of Exile 2' / 'BuildPlanner'
