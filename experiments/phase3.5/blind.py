#!/usr/bin/env python3
"""Build a blind A/B sheet for the register comparison.

Mechanical checks cannot see whether 僕 and 俺 still sound like different
people, so this is the part of the experiment that needs eyes. Candidate order
is shuffled per item and the key is written separately.

    python blind.py slice.src.tsv A_opus.tsv B_sonnet.tsv -n 20
"""
import argparse
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from batch_translator import decode_tsv  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('candidates', nargs=2)
    ap.add_argument('-n', type=int, default=20)
    ap.add_argument('--seed', type=int, default=20260910)
    args = ap.parse_args()

    src = decode_tsv(open(args.src, encoding='utf-8').read())
    trs = [decode_tsv(open(p, encoding='utf-8').read()) for p in args.candidates]
    names = [p.replace('.tsv', '') for p in args.candidates]

    rng = random.Random(args.seed)

    # Dialogue lines with enough substance to judge register on, and where the
    # two candidates actually differ - identical renderings tell us nothing.
    pool = [i for i in sorted(src)
            if src[i].startswith('「') and len(src[i]) >= 14
            and all(t.get(i, '').strip() for t in trs)
            and trs[0][i].strip() != trs[1][i].strip()]
    rng.shuffle(pool)
    picked = sorted(pool[:args.n])

    key, lines = {}, ['# Blind comparison: dialogue register', '',
                      'For each item, which Chinese rendering reads better as a person',
                      'speaking, and keeps the speaker distinct? Answer 1, 2, or tie.', '']
    for n, pid in enumerate(picked, 1):
        order = [0, 1]
        rng.shuffle(order)
        key[str(n)] = {'id': pid, '1': names[order[0]], '2': names[order[1]]}
        lines += ['## %d  (id %d)' % (n, pid),
                  'JP: %s' % src[pid], '',
                  '1) %s' % trs[order[0]][pid],
                  '2) %s' % trs[order[1]][pid], '']

    open('blind.md', 'w', encoding='utf-8').write('\n'.join(lines))
    json.dump(key, open('blind.key.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('Wrote blind.md (%d items from a pool of %d differing dialogue lines)'
          % (len(picked), len(pool)))


if __name__ == '__main__':
    main()
