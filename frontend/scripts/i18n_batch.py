"""Translate the page phrases one batch at a time, shortest (most reused) first.

    python scripts/i18n_batch.py status                 how many phrases each language still lacks
    python scripts/i18n_batch.py next <lang> [n]        print the next n untranslated English phrases (JSON list)
    python scripts/i18n_batch.py put <lang> <file.json> merge {"English": "translation"}; drops empty or placeholder-broken entries
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(HERE, '..', 'src', 'i18n', 'phrases')
LANGS = ['ur', 'zh', 'ko', 'ru', 'tr', 'it', 'nl', 'pl', 'uk', 'cs', 'ro', 'hu', 'hr', 'sr', 'sl', 'sq']
ph = re.compile(r'\{[^}]*\}|%[sd]')
load = lambda p: json.load(open(p, encoding='utf8')) if os.path.exists(p) else {}
english = sorted(load(os.path.join(DEST, 'es.json')), key=lambda s: (len(s), s))
path = lambda lang: os.path.join(DEST, f'{lang}.json')


def save(lang, d):
    json.dump(dict(sorted(d.items())), open(path(lang), 'w', encoding='utf8'), ensure_ascii=False, indent=0)


cmd = sys.argv[1]
if cmd == 'status':
    for lang in LANGS:
        have = load(path(lang))
        print(f'{lang}: {sum(1 for e in english if e in have)}/{len(english)}')
elif cmd == 'next':
    have = load(path(sys.argv[2]))
    todo = [e for e in english if e not in have][: int(sys.argv[3]) if len(sys.argv) > 3 else 300]
    print(json.dumps(todo, ensure_ascii=False))
elif cmd == 'put':
    lang, src = sys.argv[2], sys.argv[3]
    have, new = load(path(lang)), json.load(open(src, encoding='utf8'))
    bad = [k for k, v in new.items() if not str(v).strip() or sorted(ph.findall(k)) != sorted(ph.findall(str(v)))]
    unknown = [k for k in new if k not in set(english)]
    for k in bad:
        new.pop(k)
    have.update(new)
    save(lang, have)
    print(f'{lang}: +{len(new)} (dropped {len(bad)} broken, {len(unknown)} not in the phrase list); total {len(have)}')
