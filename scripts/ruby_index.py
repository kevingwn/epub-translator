#!/usr/bin/env python3
"""
Build an index of ruby (furigana) readings from an extracted EPUB.

The translator sees prose with ruby flattened to its base text, so the reading
never reaches it. That is a real loss: for katakana names and uncommon kanji the
*reading* is what decides the Chinese rendering. This index hands those readings
back, and flags likely ateji/gikun — where the reading carries a meaning the
base text does not.

Usage:
    python ruby_index.py work/source -o work/ruby_index.json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from bs4 import NavigableString
except ImportError:
    print("Error: beautifulsoup4 is required. Install with: pip install beautifulsoup4 lxml")
    sys.exit(1)

from epub_text import parse

KATAKANA = set(range(0x30A0, 0x3100))
HIRAGANA = set(range(0x3040, 0x30A0))
KANJI = set(range(0x4E00, 0xA000))


def _script(text: str) -> set:
    return {('katakana' if ord(c) in KATAKANA else
             'hiragana' if ord(c) in HIRAGANA else
             'kanji' if ord(c) in KANJI else 'other')
            for c in text if not c.isspace()}


def split_ruby(ruby) -> tuple:
    """Return (base, reading) for one <ruby> element."""
    base, reading = [], []
    for child in ruby.children:
        if isinstance(child, NavigableString):
            base.append(str(child))
        elif child.name == 'rt':
            reading.append(child.get_text())
        elif child.name == 'rp':
            continue
        elif child.name == 'rb':
            base.append(child.get_text())
        else:
            base.append(child.get_text())
    return ''.join(base).strip(), ''.join(reading).strip()


def is_ateji_candidate(base: str, reading: str) -> bool:
    """Flag readings that are unlikely to be a plain pronunciation gloss.

    Furigana over kanji is normally hiragana; a katakana reading over a kanji
    base (本気⟨マジ⟩) means the author is pairing two different senses. Ateji
    with a hiragana reading cannot be told apart mechanically — a human or the
    read-through pass has to catch those.
    """
    return 'kanji' in _script(base) and _script(reading) == {'katakana'}


def build_index(work_dir: str) -> dict:
    entries = {}
    files = 0

    for root, _dirs, names in os.walk(work_dir):
        for name in sorted(names):
            if not name.endswith(('.xhtml', '.html')):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, work_dir).replace(os.sep, '/')
            files += 1

            with open(path, 'r', encoding='utf-8') as f:
                soup = parse(f.read())

            for order, ruby in enumerate(soup.find_all('ruby')):
                base, reading = split_ruby(ruby)
                if not base:
                    continue
                key = (base, reading)
                if key in entries:
                    entries[key]['frequency'] += 1
                else:
                    entries[key] = {
                        'base': base,
                        'reading': reading,
                        'frequency': 1,
                        'first_seen': '%s#%d' % (rel, order),
                        'ateji_candidate': is_ateji_candidate(base, reading),
                    }

    rows = sorted(entries.values(),
                  key=lambda e: (-e['frequency'], e['base']))

    return {
        'files_scanned': files,
        'total_ruby': sum(e['frequency'] for e in rows),
        'unique': len(rows),
        'ateji_candidates': sum(1 for e in rows if e['ateji_candidate']),
        'entries': rows,
    }


def main():
    parser = argparse.ArgumentParser(
        description='Index ruby readings so the translator can see them')
    parser.add_argument('work_dir', help='Extracted EPUB directory')
    parser.add_argument('-o', '--output', help='Output JSON (default: stdout)')

    args = parser.parse_args()
    if not os.path.isdir(args.work_dir):
        print('Error: directory not found: %s' % args.work_dir, file=sys.stderr)
        sys.exit(1)

    index = build_index(args.work_dir)
    payload = json.dumps(index, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(payload)
        print('Indexed %d ruby annotations (%d unique, %d ateji candidates) -> %s'
              % (index['total_ruby'], index['unique'],
                 index['ateji_candidates'], args.output))
    else:
        print(payload)


if __name__ == '__main__':
    main()
