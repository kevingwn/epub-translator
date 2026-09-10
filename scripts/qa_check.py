#!/usr/bin/env python3
"""
Validate a translated chapter before it is applied back into the EPUB.

Every check here is mechanical. Things a validator cannot see - register,
whether 僕 and 俺 still sound like different people in Chinese, whether a joke
survived - are why model choice still matters; do not read a clean report as
"the translation is good".

Usage:
    python qa_check.py work/chapters/ch01 -g work/glossary.json -o ch01.qa.json
    python qa_check.py --pairs ch1_translated.json          # legacy jp+tr JSON
    python qa_check.py work/chapters/ch01 --fix-punct       # rewrite fixable punctuation

Exit codes: 0 clean, 1 warnings only, 2 errors present, 3 structural failure.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from batch_translator import decode_tsv, encode_tsv  # noqa: E402

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')

KANA_RE = re.compile('[぀-ゟ゠-ヺー-ヿ]')
JP_CHAR_RE = re.compile('[぀-ゟ゠-ヿ一-鿿]')
HANZI_RE = re.compile('[一-鿿]')

# Length ratio bounds, calibrated on 2163 paragraphs of real zh-TW output whose
# observed range is [0.286, 1.267] (p50=0.69). These bounds sit just outside it,
# so the check is silent on good prose and only fires on genuine truncation or a
# runaway generation - terse dialogue is normal, not a defect.
# The denominator must include kana: counting only kanji on the Japanese side
# triples the ratio and makes the check useless.
LEN_RATIO_MIN, LEN_RATIO_MAX = 0.25, 1.60
LEN_RATIO_MIN_CHARS = 10

MARKUP_PATTERNS = [
    (re.compile(r'</?[a-zA-Z][^>]*>'), 'HTML tag'),
    (re.compile(r'```'), 'code fence'),
    (re.compile(r'"(id|jp|tr)"\s*:'), 'JSON artifact'),
    (re.compile(r'\\u[0-9a-fA-F]{4}'), 'escaped unicode'),
    (re.compile(r'^(Here is|Here\'s|Translation:|翻譯[:：]|譯文[:：])', re.I), 'preamble'),
]

HALFWIDTH_PUNCT = {',': '，', '?': '？', '!': '！', ';': '；', ':': '：'}
PAIRS = [('「', '」'), ('『', '』'), ('（', '）'), ('《', '》')]


def load_charset(name: str) -> frozenset:
    path = os.path.join(DATA_DIR, name)
    if not os.path.exists(path):
        return frozenset()
    chars = set()
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith('#'):
                continue
            chars.update(line.strip())
    return frozenset(chars)


SIMPLIFIED = load_charset('simp_only.txt')
JP_VARIANTS = load_charset('jp_variants.txt')


# ------------------------------------------------------------------- checks

def check_pair(pid, jp, tr, glossary):
    """Return a list of (code, severity, detail) for one paragraph."""
    found = []

    if not tr or not tr.strip():
        return [('E_MISSING', 'error', 'no translation')]

    # An identical rendering is only suspicious when the source contained kana.
    # Scene dividers (＊) and lines that are just a name (「中川！」) are meant
    # to come through unchanged.
    if tr.strip() == jp.strip() and KANA_RE.search(jp):
        found.append(('E_ECHO', 'error', 'translation is identical to the source'))

    kana = sorted(set(KANA_RE.findall(tr)))
    if kana:
        found.append(('E_KANA', 'error', 'kana left untranslated: %s' % ''.join(kana)))

    simp = sorted({c for c in tr if c in SIMPLIFIED})
    if simp:
        found.append(('E_SIMPLIFIED', 'error',
                      'simplified characters: %s' % ''.join(simp)))

    shinjitai = sorted({c for c in tr if c in JP_VARIANTS})
    if shinjitai:
        found.append(('E_JPKANJI', 'error',
                      'japanese shinjitai forms: %s' % ''.join(shinjitai)))

    jp_len = len(JP_CHAR_RE.findall(jp))
    if jp_len >= LEN_RATIO_MIN_CHARS:
        ratio = len(HANZI_RE.findall(tr)) / jp_len
        if ratio < LEN_RATIO_MIN or ratio > LEN_RATIO_MAX:
            found.append(('E_LEN_RATIO', 'error',
                          'length ratio %.2f outside [%.2f, %.2f]'
                          % (ratio, LEN_RATIO_MIN, LEN_RATIO_MAX)))

    for pattern, label in MARKUP_PATTERNS:
        if pattern.search(tr):
            found.append(('E_MARKUP', 'error', 'contains %s' % label))
            break

    if len(tr) >= 80:
        windows = Counter(tr[i:i + 20] for i in range(len(tr) - 19))
        worst, count = windows.most_common(1)[0]
        if count >= 4:
            found.append(('E_REPEAT', 'error',
                          'segment repeats %dx: %r' % (count, worst[:20])))

    for jp_term, zh_term in glossary.items():
        if jp_term in jp and zh_term not in tr:
            found.append(('E_GLOSSARY', 'error',
                          'source has %s but translation lacks %s' % (jp_term, zh_term)))
            break

    punct = punct_issues(tr)
    if punct:
        found.append(('W_PUNCT', 'warning', '; '.join(punct)))

    return found


def punct_issues(tr):
    issues = []
    half = sorted({c for c in tr if c in HALFWIDTH_PUNCT})
    if half:
        issues.append('half-width punctuation: %s' % ''.join(half))
    if '...' in tr:
        issues.append("'...' should be '……'")
    for opener, closer in PAIRS:
        if tr.count(opener) != tr.count(closer):
            issues.append('unbalanced %s%s' % (opener, closer))
    return issues


def fix_punct(tr: str) -> str:
    """Deterministic punctuation repairs - never spend model tokens on these."""
    for half, full in HALFWIDTH_PUNCT.items():
        tr = tr.replace(half, full)
    tr = re.sub(r'\.{3,}', '……', tr)
    return tr


# ------------------------------------------------------------------ driver

def run(pairs, glossary, stem=''):
    findings, failed = [], set()
    ratios = []

    for pid in sorted(pairs):
        jp, tr = pairs[pid]
        for code, severity, detail in check_pair(pid, jp, tr, glossary):
            findings.append({
                'id': pid, 'code': code, 'severity': severity, 'detail': detail,
                'jp': jp[:60], 'tr': (tr or '')[:60],
            })
            if severity == 'error':
                failed.add(pid)
        jp_len = len(JP_CHAR_RE.findall(jp))
        if jp_len >= LEN_RATIO_MIN_CHARS and tr:
            ratios.append(len(HANZI_RE.findall(tr)) / jp_len)

    counts = Counter(f['severity'] for f in findings)
    ratios.sort()
    return {
        'chapter': stem,
        'checked': len(pairs),
        'counts': {'error': counts['error'], 'warning': counts['warning']},
        'failed_ids': sorted(failed),
        'findings': findings,
        'metrics': {
            'len_ratio_median': round(ratios[len(ratios) // 2], 3) if ratios else None,
            'len_ratio_p1': round(ratios[len(ratios) // 100], 3) if ratios else None,
            'codes': dict(Counter(f['code'] for f in findings)),
        },
    }


def load_pairs(args):
    """Return {id: (jp, tr)} plus a display stem."""
    if args.pairs:
        data = json.load(open(args.pairs, encoding='utf-8'))
        rows = data['paragraphs'] if isinstance(data, dict) else data
        return ({r['id']: (r.get('jp', ''), r.get('tr') or '') for r in rows},
                os.path.basename(args.pairs))

    stem = args.stem
    src_path = args.src or _first_existing(stem + '.src.tsv', stem + '.src.json')
    tr_path = args.tr or _first_existing(stem + '.tsv', stem + '.tr.json')
    if not src_path or not tr_path:
        raise FileNotFoundError('need %s.src.tsv and %s.tsv' % (stem, stem))

    src = _load_map(src_path)
    tr = _load_map(tr_path)
    ids = set(src) | set(tr)
    return ({pid: (src.get(pid, ''), tr.get(pid, '')) for pid in ids},
            os.path.basename(stem))


def _first_existing(*paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


def _load_map(path):
    content = open(path, encoding='utf-8').read()
    if path.endswith('.tsv'):
        return decode_tsv(content)
    data = json.loads(content)
    rows = data['paragraphs'] if isinstance(data, dict) else data
    key = 'jp' if rows and 'jp' in rows[0] and 'tr' not in rows[0] else None
    return {r['id']: (r.get('tr') or r.get('jp') or '') for r in rows} if not key \
        else {r['id']: r['jp'] for r in rows}


def load_glossary(path):
    """Load the terms E_GLOSSARY enforces.

    Only proper nouns are enforced by default. A character or place name must
    read the same on every page, but common vocabulary legitimately varies with
    context - アルバム is 專輯 on its own and 紀念冊 inside 卒業アルバム, and
    enforcing the dictionary form there produces nothing but false positives.
    Set `"strict": true` on an entry to enforce it anyway.
    """
    if not path or not os.path.exists(path):
        return {}
    data = json.load(open(path, encoding='utf-8'))
    proper = {'character', 'place', 'name_with_reading'}
    return {
        e['japanese']: (e.get('zh') or e.get('translation'))
        for e in data.get('entries', [])
        if (e.get('zh') or e.get('translation'))
        and e.get('strict', e.get('type') in proper)
    }


def main():
    parser = argparse.ArgumentParser(description='Validate a translated chapter')
    parser.add_argument('stem', nargs='?', default='',
                        help='Chapter stem; reads <stem>.src.tsv and <stem>.tsv')
    parser.add_argument('--src', help='Source file override')
    parser.add_argument('--tr', help='Translation file override')
    parser.add_argument('--pairs', help='Single JSON holding both jp and tr')
    parser.add_argument('-g', '--glossary', help='Glossary for E_GLOSSARY')
    parser.add_argument('-o', '--output', help='Write the report as JSON')
    parser.add_argument('--fix-punct', action='store_true',
                        help='Rewrite the translation file with punctuation fixed')
    parser.add_argument('--quiet', action='store_true', help='Report counts only')

    args = parser.parse_args()
    if not args.stem and not args.pairs:
        parser.error('give a chapter stem or --pairs')

    if not SIMPLIFIED:
        print('Warning: data/simp_only.txt missing - run scripts/tools/gen_charsets.py',
              file=sys.stderr)

    try:
        pairs, stem = load_pairs(args)
    except (FileNotFoundError, ValueError, KeyError) as e:
        print('Error: %s' % e, file=sys.stderr)
        sys.exit(3)

    if args.fix_punct:
        tr_path = args.tr or _first_existing(args.stem + '.tsv')
        if not tr_path or not tr_path.endswith('.tsv'):
            print('Error: --fix-punct needs a .tsv translation file', file=sys.stderr)
            sys.exit(3)
        fixed = {pid: fix_punct(tr) for pid, (_jp, tr) in pairs.items() if tr}
        with open(tr_path, 'w', encoding='utf-8') as f:
            f.write(encode_tsv(sorted(fixed.items())))
        pairs = {pid: (jp, fixed.get(pid, tr)) for pid, (jp, tr) in pairs.items()}
        print('Punctuation normalised in %s' % tr_path)

    report = run(pairs, load_glossary(args.glossary), stem)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    c = report['counts']
    print('%s: %d paragraphs, %d error(s), %d warning(s)'
          % (stem or 'chapter', report['checked'], c['error'], c['warning']))
    if report['metrics']['len_ratio_median'] is not None:
        print('  length ratio median %.2f' % report['metrics']['len_ratio_median'])
    if report['metrics']['codes']:
        for code, n in sorted(report['metrics']['codes'].items(),
                              key=lambda kv: -kv[1]):
            print('  %-14s %d' % (code, n))

    if not args.quiet:
        for f in report['findings'][:15]:
            print('  [%s] id=%d %s' % (f['code'], f['id'], f['detail']))
        if len(report['findings']) > 15:
            print('  ... %d more' % (len(report['findings']) - 15))

    sys.exit(2 if c['error'] else (1 if c['warning'] else 0))


if __name__ == '__main__':
    main()
