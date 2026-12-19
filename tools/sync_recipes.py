"""Copy the crafting research file into the app (data/recipes.json), keeping only the keys the app reads.

usage: python tools/sync_recipes.py <research recipes_1.0.json>
"""
import json
import sys
from pathlib import Path

KEEP = ('version', 'game_patch', 'legend', 'price_note', 'rules_1_0', 'glossary', 'essences', 'recipes',
        'forgemark_rules', 'bloodvial_pool', 'market_tips_kr', 'socket_rules_1_0', 'socketables_1_0',
        'real_recipes_note')


def main(src):
    d = json.loads(Path(src).read_text(encoding='utf-8'))
    out = {k: d[k] for k in KEEP if k in d}
    dst = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'recipes.json'
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(dst, len(out['recipes']), 'recipes')


if __name__ == '__main__':
    main(sys.argv[1])
