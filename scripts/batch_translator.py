#!/usr/bin/env python3
"""
Extract translatable text from EPUB XHTML and apply translations back.

Both directions walk the document through epub_text.iter_translatable(), so a
paragraph id means the same thing on each side. Matching is id-only; there is
no text or signature fallback, because there is nothing left for one to repair.

Usage:
    # Emit the source for translation (TSV is the model-facing format)
    python batch_translator.py extract source/item/xhtml/p-004.xhtml -o ch01.src.tsv
    python batch_translator.py extract source/item/xhtml/p-004.xhtml --json -o ch01.src.json

    # Apply translations into a *separate* output tree
    python batch_translator.py apply source/item/xhtml/p-004.xhtml \
        -t ch01.tsv -o build/item/xhtml/p-004.xhtml
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from bs4 import BeautifulSoup  # noqa: F401  (import checked for a clear error)
except ImportError:
    print("Error: beautifulsoup4 is required. Install with: pip install beautifulsoup4 lxml")
    sys.exit(1)

from epub_text import parse, iter_translatable, set_text


# ---------------------------------------------------------------- TSV codec

def encode_tsv(pairs) -> str:
    """Render (id, text) pairs as `id<TAB>text`, newlines escaped as literal \\n."""
    return ''.join(
        '%d\t%s\n' % (pid, text.replace('\\', '\\\\').replace('\n', '\\n'))
        for pid, text in pairs
    )


def decode_tsv(content: str) -> dict:
    """Parse `id<TAB>text` lines into {id: text}, unescaping literal \\n."""
    out = {}
    for lineno, line in enumerate(content.splitlines(), 1):
        if not line.strip():
            continue
        if '\t' not in line:
            raise ValueError('line %d has no tab separator: %r' % (lineno, line[:60]))
        raw_id, text = line.split('\t', 1)
        try:
            pid = int(raw_id.strip())
        except ValueError:
            raise ValueError('line %d has a non-numeric id: %r' % (lineno, raw_id[:30]))
        if pid in out:
            raise ValueError('line %d repeats id %d' % (lineno, pid))
        out[pid] = _unescape(text)
    return out


def _unescape(text: str) -> str:
    result, i = [], 0
    while i < len(text):
        if text[i] == '\\' and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == 'n':
                result.append('\n')
                i += 2
                continue
            if nxt == '\\':
                result.append('\\')
                i += 2
                continue
        result.append(text[i])
        i += 1
    return ''.join(result)


def load_translations(path: str) -> dict:
    """Load {id: translation} from a .tsv, or from legacy {id, jp, tr} JSON."""
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    if path.lower().endswith('.tsv'):
        return decode_tsv(content)

    data = json.loads(content)
    if isinstance(data, dict) and 'paragraphs' in data:
        rows = data['paragraphs']
    elif isinstance(data, dict) and 'translations' in data:
        rows = data['translations']
    elif isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        # {"214": "…"} overlay form
        return {int(k): v for k, v in data.items() if v}
    else:
        raise ValueError('unrecognised translations format: %s' % path)

    return {r['id']: r['tr'] for r in rows if r.get('tr') and 'id' in r}


# ------------------------------------------------------------------ extract

def extract(file_path: str, glossary_path: str = None, as_json: bool = False) -> str:
    with open(file_path, 'r', encoding='utf-8') as f:
        soup = parse(f.read())

    rows = [(pid, text) for pid, _el, text in iter_translatable(soup)]

    if not as_json:
        return encode_tsv(rows)

    result = {
        'file': file_path,
        'total': len(rows),
        'paragraphs': [{'id': pid, 'jp': text} for pid, text in rows],
    }

    if glossary_path and os.path.exists(glossary_path):
        with open(glossary_path, 'r', encoding='utf-8') as f:
            glossary = json.load(f)
        all_text = ' '.join(t for _, t in rows)
        relevant = [
            {'jp': e['japanese'], 'zh': e.get('zh') or e.get('translation')}
            for e in glossary.get('entries', [])
            if (e.get('zh') or e.get('translation')) and e.get('japanese') in all_text
        ]
        if relevant:
            result['glossary'] = relevant

    return json.dumps(result, ensure_ascii=False, indent=2)


# -------------------------------------------------------------------- apply

def apply_translations(source_path: str, translations: dict, output_path: str) -> dict:
    """Write source_path translated into output_path. Never writes to source."""
    src = os.path.realpath(source_path)
    dst = os.path.realpath(output_path)
    if src == dst:
        raise ValueError(
            'refusing to overwrite the source file (%s). Translated output must go '
            'to a separate build tree so the pipeline stays re-runnable.' % source_path
        )

    with open(source_path, 'r', encoding='utf-8') as f:
        soup = parse(f.read())

    applied, missing = 0, []
    total = 0
    for pid, element, _text in iter_translatable(soup):
        total += 1
        translation = translations.get(pid)
        if translation:
            set_text(soup, element, translation)
            applied += 1
        else:
            missing.append(pid)

    unknown = sorted(set(translations) - set(range(total)))

    parent = os.path.dirname(dst)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = dst + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(str(soup))
    os.replace(tmp, dst)

    return {
        'applied': applied,
        'total': total,
        'missing_ids': missing,
        'unknown_ids': unknown,
        'output': output_path,
    }


# --------------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(
        description='Extract EPUB text for translation and apply it back',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s extract source/item/xhtml/p-004.xhtml -o ch01.src.tsv
  %(prog)s apply   source/item/xhtml/p-004.xhtml -t ch01.tsv -o build/item/xhtml/p-004.xhtml
        """,
    )
    sub = parser.add_subparsers(dest='command')

    p_extract = sub.add_parser('extract', help='Emit translatable text')
    p_extract.add_argument('file', help='XHTML file')
    p_extract.add_argument('-o', '--output', help='Output file (default: stdout)')
    p_extract.add_argument('-g', '--glossary', help='Glossary to embed (--json only)')
    p_extract.add_argument('--json', action='store_true',
                           help='Emit JSON instead of TSV')

    p_apply = sub.add_parser('apply', help='Apply translations into a build tree')
    p_apply.add_argument('file', help='Source XHTML file (read-only)')
    p_apply.add_argument('-t', '--translations', required=True,
                         help='Translations .tsv (or legacy .json)')
    p_apply.add_argument('-o', '--output', required=True,
                         help='Output XHTML path; must differ from the source')

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == 'extract':
        out = extract(args.file, args.glossary, args.json)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(out)
            n = out.count('\n') if not args.json else json.loads(out)['total']
            print('Extracted %d paragraphs to %s' % (n, args.output))
        else:
            print(out)

    elif args.command == 'apply':
        try:
            translations = load_translations(args.translations)
            result = apply_translations(args.file, translations, args.output)
        except ValueError as e:
            print('Error: %s' % e, file=sys.stderr)
            sys.exit(1)

        print('Applied %d/%d paragraphs -> %s'
              % (result['applied'], result['total'], result['output']))
        if result['missing_ids']:
            ids = result['missing_ids']
            print('  WARNING: %d paragraph(s) had no translation: %s%s'
                  % (len(ids), ids[:10], ' ...' if len(ids) > 10 else ''),
                  file=sys.stderr)
        if result['unknown_ids']:
            ids = result['unknown_ids']
            print('  WARNING: %d translation id(s) not present in the source: %s%s'
                  % (len(ids), ids[:10], ' ...' if len(ids) > 10 else ''),
                  file=sys.stderr)
        if result['missing_ids'] or result['unknown_ids']:
            sys.exit(1)


if __name__ == '__main__':
    main()
