"""Hourly price-history feed (GitHub Actions, .github/workflows/price-feed.yml).

User 2026-12-21: keep the price history on GitHub so it keeps growing while the PC is off. Every hour this fetches
poe.ninja's public prices once per category (same code as the app's 시세표), adds one point per item to the
history (hourly for 48 hours, daily for 90 days, 4 significant digits, items unseen for 90 days dropped) and writes
history.json.gz + meta.json. The workflow force-pushes them as ONE commit on the `price-data` branch, so the repo
never grows. Not affiliated with GGG; network only.

    python tools/price_feed.py OUT_DIR [OLD_HISTORY.json.gz]
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp())   # cache dir for board.fetch (thrown away)

from poe2coach.market import board, prices   # noqa: E402


def main(out: Path, old: Path | None):
    hist = {}
    if old and old.exists():
        try:
            hist = json.loads(gzip.decompress(old.read_bytes()))
        except (OSError, ValueError):
            hist = {}
    league = prices.current_league()
    if not league:
        raise SystemExit('poe.ninja did not answer (no league)')
    got = board.load(league, uniques=True)
    if not got['rows']:
        raise SystemExit('no prices: ' + ', '.join(got['failed']))
    now = time.time()
    board.record(hist, league, got['rows'], now)
    out.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(hist, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    (out / 'history.json.gz').write_bytes(gzip.compress(raw, 9, mtime=0))
    meta = {'updated': int(now), 'league': league, 'items': len(got['rows']), 'failed': got['failed'],
            'source': 'poe.ninja public economy API (hourly), collected by POE2 Coach. Not affiliated with GGG.'}
    (out / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{league}: {len(got["rows"])} items, history {len(raw)} bytes raw, '
          f'{(out / "history.json.gz").stat().st_size} gz, failed {got["failed"]}')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
