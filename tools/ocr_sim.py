"""OCR misread simulation for name matching (user 2026-12-25: "시뮬레이션해서 최대한 접근").

Takes every Korean item name the coach knows offline (currency, runes, omens, bases...), damages it the way Windows
OCR does on the game's font (home captures 2026-12-24: dropped last syllable, one stroke misread, a syllable read
as '?', split/joined spaces, 1x -> lx/Ix/1)( ), runs it through market.reward_pick.find_choices and counts:
  right    = the right name, shown as sure
  unsure   = shown as "확인 필요" / guess (never priced as sure)
  wrong    = another name shown as SURE  (the one that must go to 0)
  missed   = nothing found
Simulated only: real speed and real reads need the player's PC.

    python3 tools/ocr_sim.py [--seed 1] [--per 3]
"""
import argparse
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.market import reward_pick as R  # noqa: E402

# similar-looking jamo swaps seen in Korean OCR (one stroke more/less)
SIMILAR = {'ㅏ': 'ㅑㅓ', 'ㅓ': 'ㅏㅕ', 'ㅗ': 'ㅜㅛ', 'ㅜ': 'ㅗㅠ', 'ㅡ': 'ㅜ', 'ㅣ': 'ㅏ', 'ㅐ': 'ㅔㅒ', 'ㅔ': 'ㅐ',
           'ㄱ': 'ㅋ', 'ㄷ': 'ㅌㄹ', 'ㅂ': 'ㅍ', 'ㅈ': 'ㅊ', 'ㅇ': 'ㅎ', 'ㄴ': 'ㄷ', 'ㅁ': 'ㅂ', 'ㄹ': 'ㄷ'}
L = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
V = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'
T = ' ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ'


def split(ch):
    c = ord(ch) - 0xAC00
    return L[c // 588], V[(c % 588) // 28], T[c % 28]


def join(l, v, t):
    return chr(0xAC00 + L.index(l) * 588 + V.index(v) * 28 + T.index(t))


def stroke(ch, rnd):
    if not ('가' <= ch <= '힣'):
        return ch
    l, v, t = split(ch)
    opts = []
    if l in SIMILAR:
        opts += [(x, v, t) for x in SIMILAR[l] if x in L]
    if v in SIMILAR:
        opts += [(l, x, t) for x in SIMILAR[v] if x in V]
    if t != ' ':
        opts.append((l, v, ' '))                     # final consonant lost
    return join(*rnd.choice(opts)) if opts else ch


def damages(name, rnd):
    syl = [i for i, c in enumerate(name) if '가' <= c <= '힣']
    out = {}
    if len(name) >= 5:
        out['drop_last'] = name[:-1]
    if len(name) >= 7:
        out['drop_last2'] = name[:-2]
    if syl:
        i = rnd.choice(syl)
        out['stroke'] = name[:i] + stroke(name[i], rnd) + name[i + 1:]
        j = rnd.choice(syl)
        out['unread_mark'] = name[:j] + '?' + name[j + 1:]           # "물?피해"
        out['spaces'] = name.replace(' ', '') if ' ' in name else name[:len(name) // 2] + ' ' + name[len(name) // 2:]
    if len(syl) >= 4:
        a, b = rnd.sample(syl, 2)
        n2 = list(name)
        n2[a] = stroke(n2[a], rnd)
        n2[b] = stroke(n2[b], rnd)
        out['two_strokes'] = ''.join(n2)
    return out


shown_of = {}
COUNTS = ['3x ', 'lx ', 'Ix ', '1)( ', '12x ', '']


def classify(found, en, bad=None, exact=None):
    if exact is not None and bad is not None and R._norm(bad) in exact and exact[R._norm(bad)] != en:
        return 'other_name'            # the misread IS another real name ("여진 III" -> "여진 II"): no reader can tell
    if not found:
        return 'missed'
    c = found[0]
    unsure = c.get('ambiguous') or (c.get('fuzzy') is not None and c['fuzzy'] < R.FUZZY_SURE)
    if unsure:
        return 'unsure'
    if c['en'] == en:
        return 'right'
    return 'other_name' if shown_of.get(c['en']) == shown_of.get(en) else 'wrong'   # two items, one Korean name


def run(seed=1, per=1, show_wrong=0):
    rnd = random.Random(seed)
    forms = R._offline_forms()
    names = {}
    for n, en, shown in forms:
        if R._HANGUL.search(shown) and len(shown.replace(' ', '')) >= 3:
            names.setdefault(en, shown)
    exact = {n: en for n, en, _s in forms}
    shown_of.update(names)
    tally = {}
    wrong = []
    for en, shown in sorted(names.items()):
        for _ in range(per):
            for kind, bad in damages(shown, rnd).items():
                line = rnd.choice(COUNTS) + bad
                res = classify(R.find_choices(line, forms), en, bad, exact)
                tally.setdefault(kind, Counter())[res] += 1
                if res == 'wrong':
                    wrong.append((kind, shown, bad, R.find_choices(line, forms)[0]['shown']))
    total = Counter()
    for k, c in tally.items():
        total.update(c)
    return names, tally, total, wrong


def report(tally, total):
    lines = []
    for k in sorted(tally):
        c = tally[k]
        n = sum(c.values())
        lines.append(f'{k:12} n={n:5}  맞음 {c["right"] / n:6.1%}  확인필요 {c["unsure"] / n:6.1%}  '
                     f'틀림 {c["wrong"] / n:6.2%}  못찾음 {c["missed"] / n:6.1%}  다른이름과같음 {c["other_name"] / n:5.1%}')
    n = sum(total.values())
    lines.append(f'{"전체":12} n={n:5}  맞음 {total["right"] / n:6.1%}  확인필요 {total["unsure"] / n:6.1%}  '
                 f'틀림 {total["wrong"] / n:6.2%}  못찾음 {total["missed"] / n:6.1%}  다른이름과같음 {total["other_name"] / n:5.1%}')
    return '\n'.join(lines)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--per', type=int, default=1)
    ap.add_argument('--wrong', type=int, default=0)
    a = ap.parse_args()
    names, tally, total, wrong = run(a.seed, a.per)
    print(f'이름 {len(names)}개')
    print(report(tally, total))
    for w in wrong[:a.wrong]:
        print('  틀림:', w)
