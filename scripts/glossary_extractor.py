#!/usr/bin/env python3
"""
Glossary Extractor - Extract key terms from Japanese EPUB for consistent translation.

Identifies character names, place names, and recurring terms to establish
translations before the main translation pass.

Usage:
    python glossary_extractor.py ./epub_work --output glossary.json
    python glossary_extractor.py ./epub_work --analyze  # Show candidates only
"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("Error: beautifulsoup4 is required. Install with: pip install beautifulsoup4 lxml")
    sys.exit(1)


# Patterns for Japanese text analysis
PATTERNS = {
    # Kanji names (2-4 kanji characters, common for names)
    'kanji_name': re.compile(r'[\u4e00-\u9fff]{2,4}'),

    # Katakana words (often foreign names, places, or loanwords)
    'katakana': re.compile(r'[\u30a0-\u30ff\u30fc]{2,}'),

    # Names with honorifics (strong indicator of character names)
    'with_honorific': re.compile(r'([\u4e00-\u9fff]{1,4}|[\u30a0-\u30ff]{2,})(さん|くん|ちゃん|様|さま|殿|先生|先輩|後輩|氏)'),

    # Quoted names or terms (「」often contain important terms)
    'quoted': re.compile(r'「([^」]{1,20})」'),

    # Ruby annotations (base text often contains names)
    'ruby_base': re.compile(r'<ruby>([^<]+)<rt>'),
}

# Common words to exclude from glossary candidates
EXCLUDE_WORDS = {
    # Common verbs/adjectives that might match patterns
    '自分', '今日', '明日', '昨日', '時間', '場所', '本当', '大丈夫',
    '一人', '二人', '何人', '全員', '皆様', '彼女', '彼氏',
    # Common katakana words
    'コーヒー', 'テーブル', 'ドア', 'ベッド', 'カップ', 'グラス',
    'ページ', 'メール', 'スマホ', 'パソコン', 'インターネット',
}


def extract_text_from_xhtml(file_path: str) -> str:
    """Extract all text content from an XHTML file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        soup = BeautifulSoup(content, 'lxml')
        return soup.get_text()
    except Exception as e:
        return ''


def extract_ruby_bases(file_path: str) -> list:
    """Extract base text from ruby annotations (often names)."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        soup = BeautifulSoup(content, 'lxml')

        bases = []
        for ruby in soup.find_all('ruby'):
            # Get base text (everything except rt/rp)
            base = ''
            reading = ''
            for child in ruby.children:
                if hasattr(child, 'name'):
                    if child.name == 'rt':
                        reading = child.get_text()
                    elif child.name == 'rb':
                        base += child.get_text()
                    elif child.name != 'rp':
                        base += child.get_text() if hasattr(child, 'get_text') else str(child)
                else:
                    base += str(child)

            base = base.strip()
            reading = reading.strip()
            if base and len(base) >= 2:
                bases.append({
                    'base': base,
                    'reading': reading,
                    'source': 'ruby'
                })

        return bases
    except Exception:
        return []


def find_name_candidates(text: str) -> dict:
    """Find potential character/place names in text."""
    candidates = {
        'with_honorific': [],
        'katakana': [],
        'kanji_name': [],
        'quoted': [],
    }

    # Names with honorifics (highest confidence)
    for match in PATTERNS['with_honorific'].finditer(text):
        name = match.group(1)
        honorific = match.group(2)
        if name not in EXCLUDE_WORDS:
            candidates['with_honorific'].append({
                'term': name,
                'honorific': honorific,
                'full': match.group(0),
            })

    # Katakana words (likely foreign names or terms)
    for match in PATTERNS['katakana'].finditer(text):
        word = match.group(0)
        if word not in EXCLUDE_WORDS and len(word) >= 3:
            candidates['katakana'].append(word)

    # Kanji sequences (potential names, but less certain)
    for match in PATTERNS['kanji_name'].finditer(text):
        word = match.group(0)
        if word not in EXCLUDE_WORDS:
            candidates['kanji_name'].append(word)

    # Quoted terms
    for match in PATTERNS['quoted'].finditer(text):
        term = match.group(1)
        if len(term) >= 2 and len(term) <= 15:
            candidates['quoted'].append(term)

    return candidates


def analyze_epub_for_glossary(work_dir: str) -> dict:
    """Analyze all content files in an extracted EPUB for glossary candidates."""
    manifest_path = os.path.join(work_dir, 'manifest.json')

    if os.path.exists(manifest_path):
        with open(manifest_path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
        files = list(manifest.get('files', {}).keys())
    else:
        # Find XHTML files manually
        files = []
        for root, _, filenames in os.walk(work_dir):
            for filename in filenames:
                if filename.endswith(('.xhtml', '.html')):
                    files.append(os.path.relpath(os.path.join(root, filename), work_dir))

    # Collect all text and candidates
    all_text = ''
    all_ruby = []
    all_candidates = {
        'with_honorific': [],
        'katakana': [],
        'kanji_name': [],
        'quoted': [],
    }

    for file_path in files:
        full_path = os.path.join(work_dir, file_path)
        if os.path.exists(full_path):
            text = extract_text_from_xhtml(full_path)
            all_text += text + '\n'

            # Get ruby bases
            ruby_bases = extract_ruby_bases(full_path)
            all_ruby.extend(ruby_bases)

            # Find candidates
            candidates = find_name_candidates(text)
            for key in all_candidates:
                all_candidates[key].extend(candidates[key])

    # Count frequencies
    results = {
        'characters': [],      # High confidence character names
        'terms': [],           # Important terms/places
        'uncertain': [],       # Need review
        'ruby_terms': [],      # Terms from ruby annotations
    }

    # Process names with honorifics (highest confidence)
    honorific_counter = Counter()
    for item in all_candidates['with_honorific']:
        honorific_counter[item['term']] += 1

    for name, count in honorific_counter.most_common():
        if count >= 2:  # Appears at least twice
            results['characters'].append({
                'japanese': name,
                'reading': '',
                'translation': '',
                'type': 'character',
                'frequency': count,
                'confidence': 'high',
            })

    # Process katakana (likely foreign names or important terms)
    katakana_counter = Counter(all_candidates['katakana'])
    for term, count in katakana_counter.most_common(50):
        if count >= 3 and term not in [c['japanese'] for c in results['characters']]:
            results['terms'].append({
                'japanese': term,
                'reading': '',
                'translation': '',
                'type': 'katakana_term',
                'frequency': count,
                'confidence': 'medium',
            })

    # Process ruby terms (names with readings)
    ruby_counter = Counter()
    ruby_readings = {}
    for item in all_ruby:
        ruby_counter[item['base']] += 1
        if item['reading']:
            ruby_readings[item['base']] = item['reading']

    for term, count in ruby_counter.most_common(30):
        if count >= 2:
            existing = [c['japanese'] for c in results['characters']] + [t['japanese'] for t in results['terms']]
            if term not in existing:
                results['ruby_terms'].append({
                    'japanese': term,
                    'reading': ruby_readings.get(term, ''),
                    'translation': '',
                    'type': 'ruby_term',
                    'frequency': count,
                    'confidence': 'medium',
                })

    # Process quoted terms (titles, special terms)
    quoted_counter = Counter(all_candidates['quoted'])
    for term, count in quoted_counter.most_common(20):
        if count >= 3:
            existing = [c['japanese'] for c in results['characters']] + [t['japanese'] for t in results['terms']]
            if term not in existing and not any(term in e for e in existing):
                results['terms'].append({
                    'japanese': term,
                    'reading': '',
                    'translation': '',
                    'type': 'quoted_term',
                    'frequency': count,
                    'confidence': 'medium',
                })

    # Summary stats
    results['stats'] = {
        'files_analyzed': len(files),
        'total_characters': len(all_text),
        'character_names': len(results['characters']),
        'terms': len(results['terms']),
        'ruby_terms': len(results['ruby_terms']),
    }

    return results


def create_glossary(analysis: dict, include_uncertain: bool = False) -> dict:
    """Create a glossary structure from analysis results."""
    glossary = {
        'version': '1.0',
        'source_language': 'ja',
        'target_language': 'zh-Hant',
        'entries': [],
        'instructions': (
            "Fill in the 'translation' field for each entry. "
            "These translations will be used consistently throughout the book."
        ),
    }

    # Add high-confidence characters first
    for item in analysis.get('characters', []):
        glossary['entries'].append({
            'japanese': item['japanese'],
            'reading': item.get('reading', ''),
            'translation': '',
            'type': 'character',
            'frequency': item['frequency'],
            'notes': '',
        })

    # Add important terms
    for item in analysis.get('terms', []):
        glossary['entries'].append({
            'japanese': item['japanese'],
            'reading': item.get('reading', ''),
            'translation': '',
            'type': 'term',
            'frequency': item['frequency'],
            'notes': '',
        })

    # Add ruby terms
    for item in analysis.get('ruby_terms', []):
        glossary['entries'].append({
            'japanese': item['japanese'],
            'reading': item.get('reading', ''),
            'translation': '',
            'type': 'name_with_reading',
            'frequency': item['frequency'],
            'notes': f"Reading: {item.get('reading', 'N/A')}",
        })

    return glossary


def print_analysis(analysis: dict):
    """Pretty print analysis results."""
    print("\n" + "=" * 60)
    print("Glossary Candidate Analysis")
    print("=" * 60)

    stats = analysis.get('stats', {})
    print(f"\nFiles analyzed: {stats.get('files_analyzed', 0)}")
    print(f"Total text: {stats.get('total_characters', 0):,} characters")

    print("\n📌 Character Names (High Confidence):")
    print("-" * 40)
    for item in analysis.get('characters', [])[:15]:
        print(f"  {item['japanese']:12} (appears {item['frequency']}x)")

    print("\n📝 Important Terms:")
    print("-" * 40)
    for item in analysis.get('terms', [])[:15]:
        print(f"  {item['japanese']:12} [{item['type']}] (appears {item['frequency']}x)")

    print("\n💎 Ruby Terms (with readings):")
    print("-" * 40)
    for item in analysis.get('ruby_terms', [])[:10]:
        reading = f" ({item['reading']})" if item.get('reading') else ""
        print(f"  {item['japanese']}{reading:12} (appears {item['frequency']}x)")

    print("\n" + "=" * 60)
    print(f"Total glossary candidates: {len(analysis.get('characters', [])) + len(analysis.get('terms', [])) + len(analysis.get('ruby_terms', []))}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Extract glossary candidates from Japanese EPUB',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s ./epub_work --analyze                    # Show candidates
  %(prog)s ./epub_work --output glossary.json       # Create glossary file
  %(prog)s ./epub_work -o glossary.json -l en       # For English target
        """
    )

    parser.add_argument('work_dir', help='Working directory with extracted EPUB')
    parser.add_argument('--analyze', '-a', action='store_true',
                        help='Analyze only, show candidates')
    parser.add_argument('--output', '-o', help='Output glossary JSON file')
    parser.add_argument('--language', '-l', default='zh-Hant',
                        help='Target language code (default: zh-Hant)')
    parser.add_argument('--json', action='store_true',
                        help='Output raw analysis as JSON')

    args = parser.parse_args()

    if not os.path.isdir(args.work_dir):
        print(f"Error: Directory not found: {args.work_dir}")
        sys.exit(1)

    # Analyze
    analysis = analyze_epub_for_glossary(args.work_dir)

    if args.json:
        print(json.dumps(analysis, ensure_ascii=False, indent=2))
    elif args.analyze:
        print_analysis(analysis)
    elif args.output:
        glossary = create_glossary(analysis)
        glossary['target_language'] = args.language

        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(glossary, f, ensure_ascii=False, indent=2)

        print(f"\n✅ Glossary created: {args.output}")
        print(f"   Entries: {len(glossary['entries'])}")
        print(f"   Target language: {args.language}")
        print(f"\n📝 Next steps:")
        print(f"   1. Open {args.output} and fill in translations")
        print(f"   2. Use with: epub_translator.py extract --glossary {args.output}")
    else:
        print_analysis(analysis)


if __name__ == '__main__':
    main()
