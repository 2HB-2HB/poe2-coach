#!/usr/bin/env python3
"""Build POE2 Coach's offline data files.

Inputs (all local snapshots, nothing is fetched here):
  --tr      folder with gw1108/PathOfExile_Translated poe2 JSON files
            (<namespace>_en.json / <namespace>_ko.json, pinned revision 0b5e587)
  --old     folder with the 0.4.6 catalogs (ko_item_catalog.json, ko_equipment_stats.json)
  --pob     JSON produced by tools/dump_pob_data.lua from the official PoB2 source
  --tree    official GGG 1.0 passive tree data.json
  --out     destination data folder

Outputs:
  ko_stats.json   Korean modifier template -> English template
  ko_names.json   bases / classes / uniques / gems / passive names (Korean -> English)
  pob_items.json  modifiers, bases, essences and gems from PoB2 (for crafting and gems)
  passive_ko.json passive node id -> Korean name
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

RANGE = re.compile(r'\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)')
NUMBER = re.compile(r'-?\d+(?:\.\d+)?')


def canon(text):
    text = unicodedata.normalize('NFKC', text).translate(str.maketrans('−–—', '---'))
    return ' '.join(text.split())


def ko_key(text):
    return canon(text).replace('+#', '#')


def pob_template(line):
    """'+(5-8) to Strength' -> '# to Strength' (signs dropped like the translation data)."""
    line = RANGE.sub('#', line)
    line = NUMBER.sub('#', line)
    return canon(line).replace('+#', '#')


def load_pair(folder, name):
    en = json.loads((folder / f'{name}_en.json').read_text(encoding='utf-8'))
    ko = json.loads((folder / f'{name}_ko.json').read_text(encoding='utf-8'))
    return en, ko


def unique_map(pairs):
    """Korean -> English; a Korean text that maps to two English texts is dropped."""
    out = {}
    bad = set()
    for ko, en in pairs:
        ko, en = canon(ko), canon(en)
        if not ko or not en:
            continue
        if ko in out and out[ko] != en:
            bad.add(ko)
        out[ko] = en
    return {k: v for k, v in out.items() if k not in bad}, len(bad)


def build_stats(tr, old, pob_lines):
    en, ko = load_pair(tr, 'stat_translations')
    groups = defaultdict(set)
    for key, en_text in en.items():
        ko_text = ko.get(key)
        if not isinstance(en_text, str) or not isinstance(ko_text, str):
            continue
        if '\n' in en_text or '\n' in ko_text:
            # Two-line modifiers are kept as one template joined by ' / '.
            if en_text.count('\n') != ko_text.count('\n'):
                continue
            en_text = ' / '.join(canon(x) for x in en_text.split('\n'))
            ko_text = ' / '.join(canon(x) for x in ko_text.split('\n'))
        if '#' not in en_text and NUMBER.search(en_text):
            # fixed-number text is fine, it is matched literally
            pass
        if en_text.count('#') != ko_text.count('#'):
            continue
        groups[ko_key(ko_text)].add(canon(en_text))
    stats = {}
    ambiguous = 0
    for k, options in groups.items():
        if len(options) == 1:
            stats[k] = next(iter(options))
            continue
        on_items = [o for o in options if o.replace('+#', '#') in pob_lines]
        if len(on_items) == 1:
            stats[k] = on_items[0]
        else:
            ambiguous += 1
    # The 0.4.6 catalog was paired through the official trade data. It wins on conflicts.
    old_catalog = json.loads((old / 'ko_item_catalog.json').read_text(encoding='utf-8'))
    old_extra = json.loads((old / 'ko_equipment_stats.json').read_text(encoding='utf-8'))
    official = {}
    for src in (old_extra['stats'], dict(old_catalog['stats'])):
        for k, v in src.items():
            official[ko_key(k)] = canon(v)
    overridden = sum(1 for k, v in official.items() if k in stats and stats[k] != v)
    stats.update(official)
    return stats, {'templates': len(stats), 'ambiguous_dropped': ambiguous,
                   'from_trade_catalog': len(official), 'trade_catalog_overrides': overridden}


def build_names(tr, old, pob):
    names = {}
    report = {}
    base_en, base_ko = load_pair(tr, 'base_items')
    pairs = [(base_ko[k], v) for k, v in base_en.items() if k in base_ko]
    old_catalog = json.loads((old / 'ko_item_catalog.json').read_text(encoding='utf-8'))
    old_extra = json.loads((old / 'ko_equipment_stats.json').read_text(encoding='utf-8'))
    pairs += list(old_extra.get('bases', {}).items()) + list(old_catalog['bases'].items())
    names['bases'], report['bases_conflicts'] = unique_map(pairs)

    cls_en, cls_ko = load_pair(tr, 'item_classes')
    pairs = [(cls_ko[k], v) for k, v in cls_en.items() if k in cls_ko]
    pairs += list(old_catalog['classes'].items())
    extra = {'갑옷': 'Body Armours', '신발': 'Boots', '장화': 'Boots', '화살통': 'Quivers', '활': 'Bows',
             '장갑': 'Gloves', '투구': 'Helmets', '생명력 플라스크': 'Life Flasks', '마나 플라스크': 'Mana Flasks',
             '호신부': 'Charms', '주얼': 'Jewels', '육척봉': 'Quarterstaves', '도리깨': 'Flails'}
    m, report['class_conflicts'] = unique_map(pairs)
    m.update(extra)
    names['classes'] = m

    uq_en, uq_ko = load_pair(tr, 'uniques')
    pairs = [(uq_ko[k], v) for k, v in uq_en.items() if k in uq_ko] + list(old_catalog['uniques'].items())
    names['uniques'], report['unique_conflicts'] = unique_map(pairs)

    # Gem display names: base_items carries Metadata/Items/Gem(s)/... ids with the in-game names.
    gem_ids = {g['gameId']: g['name'] for g in pob['gems'] if g.get('gameId')}
    pairs = []
    for meta, en_name in base_en.items():
        if meta in gem_ids and meta in base_ko:
            pairs.append((base_ko[meta], gem_ids[meta]))
    names['gems'], report['gem_conflicts'] = unique_map(pairs)
    report.update({k + '_count': len(v) for k, v in names.items()})
    return names, report


def build_passives(tr, tree_path):
    p_en, p_ko = load_pair(tr, 'passives')
    tree = json.loads(Path(tree_path).read_text(encoding='utf-8'))
    by_en = defaultdict(set)
    for k, v in p_en.items():
        if k in p_ko:
            by_en[canon(v)].add(canon(p_ko[k]))
    out = {}
    for node_id, node in tree['nodes'].items():
        name = node.get('name') or ''
        ident = node.get('id')
        ko = None
        if ident and ident in p_ko:
            ko = canon(p_ko[ident])
        elif name and len(by_en.get(canon(name), ())) == 1:
            ko = next(iter(by_en[canon(name)]))
        if ko:
            out[node_id] = ko
    return out


def main():
    ap = argparse.ArgumentParser()
    for a in ('--tr', '--old', '--pob', '--tree', '--out'):
        ap.add_argument(a, required=True)
    args = ap.parse_args()
    tr, old, out = Path(args.tr), Path(args.old), Path(args.out)
    pob = json.loads(Path(args.pob).read_text(encoding='utf-8'))
    out.mkdir(parents=True, exist_ok=True)

    pob_lines = set()
    for m in pob['mods']:
        for line in m['lines']:
            pob_lines.add(pob_template(line))
    stats, srep = build_stats(tr, old, pob_lines)
    names, nrep = build_names(tr, old, pob)
    passives = build_passives(tr, args.tree)

    # Coverage: how many PoB2 equipment modifier templates have a Korean form.
    en_templates = {v.replace('+#', '#') for v in stats.values()}
    item_mods = [m for m in pob['mods'] if m['table'] in ('ModItem', 'ModItemExclusive', 'ModRunes', 'ModCorrupted')]
    lines = {pob_template(l) for m in item_mods for l in m['lines']}
    covered = sum(1 for l in lines if l in en_templates)

    # Korean affix names for advanced copies, by PoB2 mod id.
    mods_en, mods_ko = load_pair(tr, 'mods')
    affix_ko = {}
    for m in pob['mods']:
        if m['id'] in mods_ko and m.get('affix'):
            affix_ko[m['id']] = canon(mods_ko[m['id']])
    pob['affix_ko'] = affix_ko

    write = lambda name, data: (out / name).write_text(
        json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True), encoding='utf-8')
    write('ko_stats.json', stats)
    write('ko_names.json', names)
    write('pob_items.json', pob)
    write('passive_ko.json', passives)
    report = {'stats': srep, 'names': nrep, 'passive_names': len(passives),
              'pob_item_mod_templates': len(lines), 'pob_templates_with_korean': covered,
              'affix_names_ko': len(affix_ko)}
    write('data_report.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
