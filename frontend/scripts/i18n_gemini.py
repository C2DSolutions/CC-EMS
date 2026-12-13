"""Fill the page phrase lists with Gemini. Only interface wording is sent, never school data.

    GEMINI_TRANSLATE_KEY=... python scripts/i18n_gemini.py <lang|all> [--limit N]

Resumable: phrases already in src/i18n/phrases/<lang>.json are skipped and the file is saved after every batch. A rate limit
makes it wait and retry. {placeholders} and %s must come back unchanged, otherwise that phrase is dropped.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(HERE, '..', 'src', 'i18n', 'phrases')
KEY = os.environ.get('GEMINI_TRANSLATE_KEY', '')
MODEL = os.environ.get('GEMINI_TRANSLATE_MODEL', 'gemini-3.5-flash-lite')
BATCH = 150
NAMES = {'ur': 'Urdu', 'zh': 'Simplified Chinese', 'ko': 'Korean', 'ru': 'Russian', 'tr': 'Turkish', 'it': 'Italian', 'nl': 'Dutch',
         'pl': 'Polish', 'uk': 'Ukrainian', 'cs': 'Czech', 'ro': 'Romanian', 'hu': 'Hungarian', 'hr': 'Croatian', 'sr': 'Serbian (Latin script)',
         'sl': 'Slovenian', 'sq': 'Albanian'}
ph = re.compile(r'\{[^}]*\}|%[sd]')
load = lambda p: json.load(open(p, encoding='utf8')) if os.path.exists(p) else {}
english = sorted(load(os.path.join(DEST, 'es.json')), key=lambda s: (len(s), s))


def ask(texts, lang):
    prompt = (f'Translate these user-interface phrases of a school management app from English to {NAMES[lang]}. Use the wording a school '
              'office would expect (short, natural, consistent). Keep {placeholders}, %s, %d, numbers, emails, URLs, brand and product names, '
              'and codes unchanged. Keep any leading or trailing punctuation. Reply with only a JSON array of exactly '
              f'{len(texts)} strings in the same order.\n\n' + json.dumps(texts, ensure_ascii=False))
    body = json.dumps({'contents': [{'parts': [{'text': prompt}]}],
                       'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.2}}).encode()
    req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent', body,
                                 {'x-goog-api-key': KEY, 'Content-Type': 'application/json'})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                parts = json.load(r)['candidates'][0]['content']['parts']
            out = json.loads(''.join(p.get('text', '') for p in parts))
            if isinstance(out, list) and len(out) == len(texts):
                return [str(x) for x in out]
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                sys.exit(f'Gemini refused the request ({e.code}): {e.read().decode()[:300]}')
            time.sleep(min(60, 5 * 2 ** attempt))          # 429 and 5xx: wait, then try again
        except Exception:
            time.sleep(3 * (attempt + 1))
    return None


def run(lang, limit):
    path = os.path.join(DEST, f'{lang}.json')
    have = load(path)
    todo = [e for e in english if e not in have][:limit]
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        out = ask(chunk, lang)
        if out is None:
            print(f'{lang}: batch at {i} failed, skipped (run again to retry)', flush=True)
            continue
        for en, tr in zip(chunk, out):
            if tr.strip() and sorted(ph.findall(en)) == sorted(ph.findall(tr)):
                have[en] = tr
        json.dump(dict(sorted(have.items())), open(path, 'w', encoding='utf8'), ensure_ascii=False, indent=0)
        print(f'{lang}: {len(have)}/{len(english)}', flush=True)


if not KEY:
    sys.exit('Set GEMINI_TRANSLATE_KEY first.')
if len(sys.argv) < 2:
    sys.exit(__doc__)
limit = int(sys.argv[sys.argv.index('--limit') + 1]) if '--limit' in sys.argv else 10 ** 9
for lang in (list(NAMES) if sys.argv[1] == 'all' else [sys.argv[1]]):
    run(lang, limit)
