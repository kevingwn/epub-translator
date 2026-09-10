#!/usr/bin/env python3
"""
Round-trip tests for the extract/apply contract.

The regression these guard against: extract used to skip empty elements before
numbering while apply enumerated every element, so one `<p><br/></p>` scene
break shifted every later paragraph by one. Run with:

    python tests/test_roundtrip.py
"""

import json
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from epub_text import parse, iter_translatable, get_text, TEXT_TAGS  # noqa: E402
from batch_translator import (  # noqa: E402
    apply_translations, decode_tsv, encode_tsv, extract, load_translations,
)

# Golden sample: a real book translated before the id_map regression landed.
BACKUP = os.path.join(os.path.dirname(ROOT), 'epub-translator_backup')
EPUB = os.path.join(BACKUP, '飛び立つ君の背を見上げる - 武田綾乃 & アサダニッキ.epub')
GOLDEN_XHTML = os.path.join(BACKUP, 'epub_work_final', 'item', 'xhtml', 'p-004.xhtml')
GOLDEN_JSON = os.path.join(BACKUP, 'ch1_translated.json')

SAMPLE = '''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body>
<p>第一段</p>
<p><br/></p>
<p>第二段</p>
<p>　</p>
<p>第三段は<ruby>本気<rt>マジ</rt></ruby>だ</p>
<p>四段目<br/>続き</p>
</body></html>'''

failures = []


def check(name, condition, detail=''):
    if condition:
        print('  PASS  %s' % name)
    else:
        print('  FAIL  %s %s' % (name, detail))
        failures.append(name)


def test_blank_paragraphs_do_not_shift_ids():
    """The core regression: ids must count translatable blocks only, on both sides."""
    print('\n[1] blank paragraphs never shift ids')
    soup = parse(SAMPLE)
    rows = [(pid, text) for pid, _el, text in iter_translatable(soup)]

    check('4 translatable blocks found', len(rows) == 4, '(got %d)' % len(rows))
    check('ids are contiguous from 0', [r[0] for r in rows] == [0, 1, 2, 3])
    check('ruby reading dropped, base kept',
          rows[2][1] == '第三段は本気だ', repr(rows[2][1]))
    check('<br/> becomes newline', rows[3][1] == '四段目\n続き', repr(rows[3][1]))

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'src.xhtml')
        dst = os.path.join(tmp, 'out.xhtml')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(SAMPLE)

        translations = {0: 'ONE', 1: 'TWO', 2: 'THREE', 3: 'FOUR-A\nFOUR-B'}
        result = apply_translations(src, translations, dst)
        check('all 4 applied', result['applied'] == 4 and result['total'] == 4)

        with open(dst, encoding='utf-8') as f:
            out = parse(f.read())
        blocks = out.find_all(TEXT_TAGS)

        check('element count unchanged', len(blocks) == 6, '(got %d)' % len(blocks))
        check('id 0 landed on element 0', get_text(blocks[0]).strip() == 'ONE')
        check('blank <p><br/></p> stayed blank', not get_text(blocks[1]).strip(),
              repr(get_text(blocks[1])))
        check('id 1 landed on element 2', get_text(blocks[2]).strip() == 'TWO')
        check('blank <p>　</p> stayed blank', not get_text(blocks[3]).strip(),
              repr(get_text(blocks[3])))
        check('id 2 landed on element 4', get_text(blocks[4]).strip() == 'THREE')
        check('newline round-tripped as <br/>',
              get_text(blocks[5]).strip() == 'FOUR-A\nFOUR-B',
              repr(get_text(blocks[5])))


def test_apply_refuses_to_overwrite_source():
    print('\n[2] apply refuses to destroy the source')
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'src.xhtml')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(SAMPLE)
        try:
            apply_translations(src, {0: 'X'}, src)
            check('raises on in-place write', False, '(no exception)')
        except ValueError:
            check('raises on in-place write', True)
        with open(src, encoding='utf-8') as f:
            check('source left untouched', f.read() == SAMPLE)


def test_tsv_codec():
    print('\n[3] TSV codec round-trips')
    rows = [(0, 'plain'), (1, 'with\nnewline'), (2, 'back\\slash'), (3, '「引號」')]
    decoded = decode_tsv(encode_tsv(rows))
    check('round-trip preserves all rows', decoded == dict(rows), repr(decoded))

    for bad, why in [('noTab\n', 'missing tab'), ('x\ttext\n', 'non-numeric id'),
                     ('0\ta\n0\tb\n', 'duplicate id')]:
        try:
            decode_tsv(bad)
            check('rejects %s' % why, False, '(accepted)')
        except ValueError:
            check('rejects %s' % why, True)


def test_against_golden_sample():
    print('\n[4] reproduces the golden sample (real book, 1052 paragraphs)')
    if not (os.path.exists(EPUB) and os.path.exists(GOLDEN_XHTML)):
        print('  SKIP  golden sample not found at %s' % BACKUP)
        return

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'p-004.xhtml')
        with zipfile.ZipFile(EPUB) as z:
            with open(src, 'wb') as f:
                f.write(z.read('item/xhtml/p-004.xhtml'))

        soup = parse(open(src, encoding='utf-8').read())
        rows = list(iter_translatable(soup))
        blanks = len(soup.find_all(TEXT_TAGS)) - len(rows)
        check('1052 translatable of 1083 blocks', len(rows) == 1052,
              '(got %d)' % len(rows))
        check('31 blank scene breaks present', blanks == 31, '(got %d)' % blanks)

        golden = {p['id']: p['tr'] for p in
                  json.load(open(GOLDEN_JSON, encoding='utf-8'))['paragraphs']}
        dst = os.path.join(tmp, 'out.xhtml')
        result = apply_translations(src, golden, dst)
        check('all 1052 applied', result['applied'] == 1052, str(result['applied']))
        check('no unknown ids', not result['unknown_ids'], str(result['unknown_ids'][:5]))

        out_soup = parse(open(dst, encoding='utf-8').read())
        ref = parse(open(GOLDEN_XHTML, encoding='utf-8').read()).find_all(TEXT_TAGS)
        out = out_soup.find_all(TEXT_TAGS)
        check('same element count as golden', len(out) == len(ref),
              '%d vs %d' % (len(out), len(ref)))

        def norm(s):
            return s.strip().strip('　').replace('\n', '').strip()

        # Placement is the property under test: translation k must land on the
        # k-th translatable element. Assert that directly against the source of
        # truth rather than against the golden XHTML.
        misplaced = [pid for pid, el, _ in iter_translatable(out_soup)
                     if norm(get_text(el)) != norm(golden[pid])]
        check('every translation landed on its own paragraph', not misplaced,
              '%d misplaced, first: %s' % (len(misplaced), misplaced[:5]))

        filled_blanks = [i for i in range(len(ref))
                         if not norm(get_text(ref[i])) and norm(get_text(out[i]))]
        check('no translation leaked into a scene break', not filled_blanks,
              str(filled_blanks[:5]))

        # The golden XHTML was hand-edited after it was generated, so a handful
        # of lines no longer match ch1_translated.json. Those are content edits,
        # not placement errors: prove it by showing the XHTML, not our output,
        # is what diverged from the JSON.
        translatable_indices = [i for i, el in enumerate(out) if norm(get_text(el))]
        json_by_index = {i: golden[pid]
                         for pid, i in enumerate(translatable_indices)}

        diverged = [i for i, expected in json_by_index.items()
                    if norm(get_text(ref[i])) != norm(expected)]
        check('golden XHTML differs from golden JSON only in content',
              all(norm(get_text(out[i])) == norm(json_by_index[i]) for i in diverged),
              'our output disagrees with the JSON at %s' % diverged[:5])
        print('        (note: %d line(s) were hand-edited in the golden XHTML '
              'after generation)' % len(diverged))


def test_extract_apply_is_idempotent():
    print('\n[5] apply is idempotent')
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'src.xhtml')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(SAMPLE)
        tr = {0: 'ONE', 1: 'TWO', 2: 'THREE', 3: 'FOUR'}
        a, b = os.path.join(tmp, 'a.xhtml'), os.path.join(tmp, 'b.xhtml')
        apply_translations(src, tr, a)
        apply_translations(src, tr, b)
        check('two runs produce identical bytes',
              open(a, 'rb').read() == open(b, 'rb').read())


if __name__ == '__main__':
    test_blank_paragraphs_do_not_shift_ids()
    test_apply_refuses_to_overwrite_source()
    test_tsv_codec()
    test_against_golden_sample()
    test_extract_apply_is_idempotent()

    print('\n%s' % ('-' * 60))
    if failures:
        print('%d check(s) FAILED: %s' % (len(failures), ', '.join(failures)))
        sys.exit(1)
    print('All checks passed.')
