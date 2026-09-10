#!/usr/bin/env python3
"""
Tests for qa_check.py.

Two things are being pinned down here. Positively: each check fires on the
defect it names. Negatively - and this is the part that matters - none of them
fire on ordinary good zh-TW prose. Every threshold in qa_check was calibrated
against 2683 paragraphs of real translated output; the corpus test at the end
is what keeps it that way.

    python tests/test_qa_check.py
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from qa_check import (  # noqa: E402
    JP_VARIANTS, SIMPLIFIED, check_pair, fix_punct, load_glossary, run,
)

BACKUP = os.path.join(os.path.dirname(ROOT), 'epub-translator_backup')
CORPUS = ['ch1', 'ch2', 'ch3', 'epilogue', 'p002']

failures = []


def check(name, condition, detail=''):
    if condition:
        print('  PASS  %s' % name)
    else:
        print('  FAIL  %s %s' % (name, detail))
        failures.append(name)


def codes(jp, tr, glossary=None):
    return {c for c, _sev, _detail in check_pair(0, jp, tr, glossary or {})}


def test_charsets_loaded():
    print('\n[1] generated character sets are present and sane')
    check('simp_only.txt loaded', len(SIMPLIFIED) > 3000, str(len(SIMPLIFIED)))
    check('jp_variants.txt loaded', len(JP_VARIANTS) > 100, str(len(JP_VARIANTS)))
    for char in '理干台后里面群床予連緒說樂':
        check('%s not flagged as simplified' % char, char not in SIMPLIFIED)
        check('%s not flagged as shinjitai' % char, char not in JP_VARIANTS)
    for char in '说质处国':
        check('%s flagged as simplified' % char, char in SIMPLIFIED)
    for char in '説楽図気闘':
        check('%s flagged as shinjitai' % char, char in JP_VARIANTS)


def test_each_check_fires():
    print('\n[2] each check fires on its own defect')
    jp = '彼女は静かに窓の外を見つめていた。遠くで электричка が鳴っている。'
    long_jp = 'これは十文字以上ある日本語の文章です。' * 2

    check('E_MISSING on empty', codes(jp, '') == {'E_MISSING'})
    check('E_KANA on leftover kana', 'E_KANA' in codes(jp, '她靜靜地看著窗外です'))
    check('E_SIMPLIFIED on simplified', 'E_SIMPLIFIED' in codes(jp, '她静静地说着话'))
    check('E_JPKANJI on shinjitai', 'E_JPKANJI' in codes(jp, '交遊廣闘'))
    check('E_ECHO when source had kana',
          'E_ECHO' in codes('そうですね', 'そうですね'))
    check('E_MARKUP on a tag', 'E_MARKUP' in codes(jp, '<p>她看著窗外</p>'))
    check('E_MARKUP on a preamble',
          'E_MARKUP' in codes(jp, 'Here is the translation: 她看著窗外'))
    check('E_REPEAT on a degenerate loop',
          'E_REPEAT' in codes(long_jp, '她靜靜地看著窗外遠處傳來電車聲響' * 5))
    check('E_LEN_RATIO on truncation',
          'E_LEN_RATIO' in codes(long_jp, '她。'))
    check('E_LEN_RATIO on runaway',
          'E_LEN_RATIO' in codes(long_jp, '她' * 200))
    check('W_PUNCT on half-width', 'W_PUNCT' in codes(jp, '她看著窗外,遠處有聲音'))
    check('W_PUNCT on unbalanced quotes', 'W_PUNCT' in codes(jp, '「她看著窗外'))

    glossary = {'みぞれ': '霙'}
    check('E_GLOSSARY when a name is dropped',
          'E_GLOSSARY' in codes('みぞれは笑った。', '她笑了。', glossary))
    check('no E_GLOSSARY when the name is present',
          'E_GLOSSARY' not in codes('みぞれは笑った。', '霙笑了。', glossary))


def test_deliberate_false_positives_stay_silent():
    print('\n[3] known false-positive traps stay silent')
    check('scene divider is not an echo', not codes('＊', '＊'))
    check('name-only line is not an echo', not codes('「中川！」', '「中川！」'))
    check('处理 does not flag 理', 'E_SIMPLIFIED' not in codes('処理する', '處理'))
    check('群/床/台/予 are ordinary traditional',
          not (codes('たいへん', '群床台予') & {'E_SIMPLIFIED', 'E_JPKANJI'}))
    check('terse dialogue is not truncation',
          'E_LEN_RATIO' not in codes('「べつに、そんなつもりはないけど」', '「也沒有啦。」'))
    check('short paragraphs skip the ratio check',
          'E_LEN_RATIO' not in codes('うん。', '嗯。'))


def test_glossary_enforces_proper_nouns_only():
    print('\n[4] glossary enforces proper nouns, not common vocabulary')
    path = os.path.join(BACKUP, 'glossary.json')
    if not os.path.exists(path):
        print('  SKIP  glossary not found')
        return
    enforced = load_glossary(path)
    raw = json.load(open(path, encoding='utf-8'))['entries']
    check('character names are enforced', '夏紀' in enforced)
    check('place names are enforced', '北宇治高校' in enforced)
    check('common vocabulary is not enforced', 'アルバム' not in enforced)
    check('enforced set is much smaller than the glossary',
          len(enforced) < len(raw) / 2,
          '%d of %d' % (len(enforced), len(raw)))


def test_fix_punct():
    print('\n[5] --fix-punct repairs deterministically')
    check('half-width comma', fix_punct('她看著窗外,遠處') == '她看著窗外，遠處')
    check('ellipsis', fix_punct('然後...沒有了') == '然後……沒有了')
    check('leaves good text alone', fix_punct('「她看著窗外。」') == '「她看著窗外。」')


def test_silent_on_real_corpus():
    """The calibration test: good prose must produce essentially no errors."""
    print('\n[6] silent on 2683 paragraphs of real translated output')
    if not os.path.exists(os.path.join(BACKUP, 'ch1_translated.json')):
        print('  SKIP  corpus not found at %s' % BACKUP)
        return

    glossary = load_glossary(os.path.join(BACKUP, 'glossary.json'))
    total, errors, all_codes = 0, 0, {}
    for name in CORPUS:
        rows = json.load(open(os.path.join(BACKUP, '%s_translated.json' % name),
                              encoding='utf-8'))['paragraphs']
        pairs = {r['id']: (r.get('jp', ''), r.get('tr') or '') for r in rows}
        report = run(pairs, glossary, name)
        total += report['checked']
        errors += report['counts']['error']
        for code, n in report['metrics']['codes'].items():
            all_codes[code] = all_codes.get(code, 0) + n
        check('%s median length ratio in [0.60, 0.80]' % name,
              0.60 <= report['metrics']['len_ratio_median'] <= 0.80,
              str(report['metrics']['len_ratio_median']))

    print('        %d paragraphs, %d error(s): %s' % (total, errors, all_codes))
    # Two known genuine defects survive in this corpus: 交遊廣闘 (should be 闊)
    # and a dropped 優子. Anything much above that is a regression in the checks.
    check('at most 3 errors across the whole corpus', errors <= 3, str(errors))


if __name__ == '__main__':
    test_charsets_loaded()
    test_each_check_fires()
    test_deliberate_false_positives_stay_silent()
    test_glossary_enforces_proper_nouns_only()
    test_fix_punct()
    test_silent_on_real_corpus()

    print('\n%s' % ('-' * 60))
    if failures:
        print('%d check(s) FAILED: %s' % (len(failures), ', '.join(failures)))
        sys.exit(1)
    print('All checks passed.')
