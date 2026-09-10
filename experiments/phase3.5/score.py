#!/usr/bin/env python3
"""Score the Phase 3.5 model comparison.

    python score.py slice.src.tsv A_opus.tsv B_sonnet.tsv
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from batch_translator import decode_tsv  # noqa: E402
import qa_check  # noqa: E402

JP = re.compile('[぀-ゟ゠-ヿ一-鿿]')
ZH = re.compile('[一-鿿]')

# Quota weight relative to Sonnet 5, from list pricing ($5/$25 vs $2/$10).
WEIGHT = {'opus': 2.5, 'sonnet': 1.0}


def est_tokens(text):
    """Rough token count: CJK runs ~1 token/char, latin ~1 per 4 chars."""
    cjk = len(JP.findall(text))
    return cjk + max(0, (len(text) - cjk)) // 4


def score(src, tr, glossary, label):
    pairs = {i: (src.get(i, ''), tr.get(i, '')) for i in set(src) | set(tr)}
    report = qa_check.run(pairs, glossary, label)
    errors = {c: n for c, n in report['metrics']['codes'].items()
              if not c.startswith('W_')}
    return report, errors


def main():
    src_path, *candidates = sys.argv[1:]
    src = decode_tsv(open(src_path, encoding='utf-8').read())
    glossary = qa_check.load_glossary('work/glossary.json')

    src_tokens = sum(est_tokens(t) for t in src.values())
    print('Source slice: %d paragraphs, %d JP chars, ~%d tokens'
          % (len(src), sum(len(t) for t in src.values()), src_tokens))
    print('Glossary enforced (proper nouns): %d entries\n' % len(glossary))

    results = {}
    for path in candidates:
        label = os.path.basename(path).replace('.tsv', '')
        tr = decode_tsv(open(path, encoding='utf-8').read())
        report, errors = score(src, tr, glossary, label)

        out_tokens = sum(est_tokens(t) for t in tr.values())
        ratios = sorted(len(ZH.findall(tr.get(i, ''))) / len(JP.findall(src[i]))
                        for i in src if len(JP.findall(src[i])) >= 10 and tr.get(i))

        results[label] = {
            'report': report, 'errors': errors,
            'out_tokens': out_tokens,
            'covered': sum(1 for i in src if tr.get(i, '').strip()),
            'median_ratio': ratios[len(ratios) // 2] if ratios else 0,
        }

        print('== %s ==' % label)
        print('  paragraphs translated : %d/%d' % (results[label]['covered'], len(src)))
        print('  output tokens (est)   : %d' % out_tokens)
        print('  median length ratio   : %.3f' % results[label]['median_ratio'])
        print('  ERRORS                : %d  %s'
              % (sum(errors.values()), errors or '(none)'))
        print('  warnings              : %d  %s'
              % (report['counts']['warning'],
                 {c: n for c, n in report['metrics']['codes'].items()
                  if c.startswith('W_')}))
        print('  failed ids            : %s%s'
              % (report['failed_ids'][:12],
                 ' ...' if len(report['failed_ids']) > 12 else ''))
        print()

    json.dump({k: {'errors': v['errors'], 'failed_ids': v['report']['failed_ids'],
                   'out_tokens': v['out_tokens'], 'covered': v['covered'],
                   'median_ratio': v['median_ratio'],
                   'findings': [f for f in v['report']['findings']
                                if f['severity'] == 'error']}
               for k, v in results.items()},
              open('score.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('Wrote score.json')

    # Quota model: initial pass + one Opus revision round over failed ids.
    print('== Estimated quota (relative units, Sonnet input=1) ==')
    print('%-14s %10s %10s %10s %10s' %
          ('candidate', 'in', 'out', 'revision', 'TOTAL'))
    for label, v in results.items():
        tier = 'opus' if 'opus' in label.lower() else 'sonnet'
        w = WEIGHT[tier]
        # Output is priced 5x input on both tiers.
        initial = src_tokens * w + v['out_tokens'] * 5 * w
        n_failed = len(v['report']['failed_ids'])
        if n_failed:
            # Revision goes to Opus: failed source + neighbours in, new text out.
            rev_in = sum(est_tokens(src.get(i, '')) for i in v['report']['failed_ids']) * 3
            rev_out = sum(est_tokens(src.get(i, '')) for i in v['report']['failed_ids'])
            revision = (rev_in + rev_out * 5) * WEIGHT['opus'] + src_tokens * 0.15
        else:
            revision = 0
        print('%-14s %10d %10d %10d %10d'
              % (label, src_tokens * w, v['out_tokens'] * 5 * w,
                 revision, initial + revision))


if __name__ == '__main__':
    main()
