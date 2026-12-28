"""Check this folder: JSON shape, every cited video is a transcript that was read, times inside the text format. Exit code 1 on any problem.

    python round6/check.py"""
import json
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
V = {v['id']: v for v in json.loads((D / 'videos.json').read_text(encoding='utf-8'))['videos']}
M = json.loads((D / 'methods.json').read_text(encoding='utf-8'))['methods']
A = json.loads((D / 'answers.json').read_text(encoding='utf-8'))['answers']
text = (D / 'README.md').read_text(encoding='utf-8')
bad = []
for v in V.values():
    if v['label'] == '제목만 확인' and v.get('steps'):
        bad.append((v['id'], 'steps from a title only'))
    if not v['url'].startswith('https://www.youtube.com/watch?v='):
        bad.append((v['id'], 'url'))
for x in M + A:
    if not x['evidence']:
        bad.append((x['id'], 'no evidence'))
    for e in x['evidence']:
        if e['video'] not in V or V[e['video']]['label'] == '제목만 확인':
            bad.append((x['id'], 'cites a video that was not read', e['video']))
        if not re.search(r'\d\d:\d\d', e['at']):
            bad.append((x['id'], 'no time', e['at']))
for x in M:
    if len(x['steps']) < 2 or not x['can_lose']:
        bad.append((x['id'], 'steps or can_lose missing'))
    if f"### {x['id'].split('_')[0]} " not in text:
        bad.append((x['id'], 'not in README'))
for i in re.findall(r'watch\?v=([\w-]{11})', text):
    if i not in V:
        bad.append(('README', 'unknown video', i))
print(f'{len(V)} videos, {len(M)} methods, {len(A)} answers, {len(bad)} problems')
for b in bad:
    print(' ', *b)
sys.exit(bool(bad))
