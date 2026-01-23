#!/usr/bin/env python3
"""
Batch EPUB Translator - Optimized for performance.

Instead of editing line-by-line, this script:
1. Extracts all translatable text to a simple format
2. Claude translates in bulk (fewer API calls)
3. Writes the entire translated file at once

This dramatically reduces the number of tool calls from hundreds to just a few.

Usage:
    # Extract text for batch translation
    python batch_translator.py extract "chapter.xhtml" -o chapter_text.json

    # After translation, apply and write entire file
    python batch_translator.py apply "chapter.xhtml" -t chapter_translated.json

    # Or use inline mode for smaller files (outputs HTML with markers)
    python batch_translator.py inline "chapter.xhtml"

    # Fix text drift in translated JSON (resync JP text with original)
    python batch_translator.py resync chapter_translated.json -s chapter_original.json
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

try:
    from bs4 import BeautifulSoup, NavigableString, Comment
except ImportError:
    print("Error: beautifulsoup4 is required. Install with: pip install beautifulsoup4 lxml")
    sys.exit(1)


def normalize_text(text: str) -> str:
    """
    Normalize text for reliable matching across character variants.

    This handles issues like:
    - 辭 vs 辞 (variant kanji forms that NFKC doesn't handle)
    - Full-width vs half-width characters
    - Different Unicode normalization forms
    """
    # NFKC normalization converts variant forms to their canonical equivalents
    text = unicodedata.normalize('NFKC', text)

    # Additional CJK variant character mappings that NFKC doesn't handle
    # These are traditional/simplified or old/new form variants
    cjk_variants = {
        '辭': '辞',  # resign (traditional -> simplified)
        '說': '説',  # speak
        '爲': '為',  # for/because
        '來': '来',  # come
        '與': '与',  # and/with
        '從': '従',  # follow
        '國': '国',  # country
        '會': '会',  # meet
        '學': '学',  # study
        '樂': '楽',  # music/joy
        '廣': '広',  # wide
        '關': '関',  # barrier/connection
        '邊': '辺',  # side
        '體': '体',  # body
        '點': '点',  # point
        '變': '変',  # change
        '聲': '声',  # voice
        '應': '応',  # respond
        '當': '当',  # should
        '發': '発',  # emit
        '對': '対',  # opposite
        '體': '体',  # body
        '舊': '旧',  # old
        '畫': '画',  # drawing
        '譯': '訳',  # translate
        '証': '証',  # proof
        '讀': '読',  # read
        '實': '実',  # reality
        '處': '処',  # place
        '氣': '気',  # spirit/energy
        # Additional common variants
        '眉尾': '眉尻',  # eyebrow end (specific phrase that agents sometimes change)
    }

    for old, new in cjk_variants.items():
        text = text.replace(old, new)

    # Strip leading/trailing whitespace including full-width spaces
    text = text.strip().strip('　').strip()
    return text


def compute_text_signature(text: str) -> str:
    """
    Compute a fuzzy signature for text matching as a fallback.

    This creates a signature based on:
    - First 20 chars + last 20 chars
    - Length (rounded to nearest 10)

    This helps match text even when there are minor character variations.
    """
    text = normalize_text(text)
    if len(text) < 50:
        return f"{len(text)//10}:{text}"
    return f"{len(text)//10}:{text[:20]}...{text[-20:]}"


def process_ruby(element, mode='remove'):
    """Process ruby elements - extract base text only by default."""
    base_text = ''
    for child in element.children:
        if isinstance(child, NavigableString):
            base_text += str(child)
        elif child.name == 'rb':
            base_text += child.get_text()
        elif child.name == 'rt' or child.name == 'rp':
            continue
        else:
            base_text += child.get_text()
    return base_text.strip()


def get_text_from_element(element) -> str:
    """Extract plain text from element, handling ruby and inline elements."""
    parts = []
    for child in element.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif child.name == 'ruby':
            parts.append(process_ruby(child))
        elif child.name == 'br':
            parts.append('\n')
        elif child.name in ['span', 'em', 'strong', 'b', 'i', 'a', 'sub', 'sup']:
            parts.append(get_text_from_element(child))
        elif isinstance(child, Comment):
            continue
        # Skip block elements inside block elements
    return ''.join(parts)


def extract_paragraphs(content: str) -> dict:
    """
    Extract paragraphs with their line numbers for batch translation.
    Returns a simple structure optimized for bulk translation.
    """
    soup = BeautifulSoup(content, 'lxml-xml')

    # Find all text-containing elements
    paragraphs = []

    # Get all p, h1-h6, and other text elements
    for element in soup.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'figcaption']):
        text = get_text_from_element(element)
        text = text.strip()

        if not text:
            continue

        # Skip if it's just whitespace or line breaks
        if not text.replace('\n', '').strip():
            continue

        # Get line number from the content
        element_str = str(element)

        paragraphs.append({
            'id': len(paragraphs),
            'tag': element.name,
            'text': text,
            'html': element_str,
        })

    return {
        'total': len(paragraphs),
        'paragraphs': paragraphs
    }


def extract_for_translation(file_path: str, glossary_path: str = None,
                            start_id: int = 0, end_id: int = None) -> dict:
    """
    Extract content for batch translation.

    Args:
        file_path: Path to XHTML file
        glossary_path: Optional glossary for reference
        start_id: Start from this paragraph ID (for chunked translation)
        end_id: End at this paragraph ID (exclusive)

    Returns dict with paragraphs ready for translation.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        data = extract_paragraphs(content)
        paragraphs = data['paragraphs']

        # Apply range filter
        if end_id is not None:
            paragraphs = paragraphs[start_id:end_id]
        elif start_id > 0:
            paragraphs = paragraphs[start_id:]

        result = {
            'file': file_path,
            'total_paragraphs': data['total'],
            'range': {
                'start': start_id,
                'end': end_id if end_id else data['total'],
            },
            'paragraphs': [
                {
                    'id': p['id'],
                    'jp': p['text'],
                    'tr': None  # Translation placeholder
                }
                for p in paragraphs
            ]
        }

        # Add glossary if provided
        if glossary_path and os.path.exists(glossary_path):
            with open(glossary_path, 'r', encoding='utf-8') as f:
                glossary = json.load(f)

            # Filter to relevant entries
            all_text = ' '.join(p['text'] for p in paragraphs)
            relevant = [
                {'jp': e['japanese'], 'tr': e['translation']}
                for e in glossary.get('entries', [])
                if e.get('translation') and e.get('japanese') in all_text
            ]

            if relevant:
                result['glossary'] = relevant[:30]  # Limit to avoid context bloat

        return result

    except Exception as e:
        return {'error': str(e)}


def apply_batch_translation(file_path: str, translations: list, output_path: str = None) -> dict:
    """
    Apply batch translations to file by replacing content.

    translations should be list of {id, jp, tr} dicts.

    Uses Unicode normalization (NFKC) for matching to handle character variants
    like 辭 vs 辞, which can differ between extraction and the source file.

    Also uses a signature-based fallback for cases where normalization isn't enough.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        soup = BeautifulSoup(content, 'lxml-xml')

        # Build translation maps: normalized text -> translation, signature -> translation
        trans_map = {}
        sig_map = {}
        for t in translations:
            if t.get('tr'):
                # Normalize the Japanese text for reliable matching
                jp_normalized = normalize_text(t['jp'])
                trans_map[jp_normalized] = t['tr']

                # Also create signature for fuzzy matching fallback
                sig = compute_text_signature(t['jp'])
                sig_map[sig] = t['tr']

        # Build ID map as the most reliable fallback if extraction matched perfectly
        id_map = {t['id']: t['tr'] for t in translations if t.get('tr') and 'id' in t}

        # Find and replace all paragraph content
        replaced = 0
        for i, element in enumerate(soup.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'figcaption'])):
            text = get_text_from_element(element).strip()
            text_normalized = normalize_text(text)

            translation = None

            # Try ID-based match first (most reliable since we use same BS4 selector)
            if i in id_map:
                translation = id_map[i]
            # Then try exact normalized text match
            elif text_normalized in trans_map:
                translation = trans_map[text_normalized]
            else:
                # Fallback to signature matching
                sig = compute_text_signature(text)
                if sig in sig_map:
                    translation = sig_map[sig]

            if translation:
                # Preserve leading full-width space indent if original had one
                leading_space = ''
                original_text = element.get_text()
                if original_text.startswith('　'):
                    leading_space = '　'

                # Clear element and add translated text
                element.clear()

                # Handle line breaks in translation
                lines = translation.split('\n')
                for i, line in enumerate(lines):
                    if i == 0 and leading_space:
                        element.append(NavigableString(leading_space + line))
                    else:
                        element.append(NavigableString(line))
                    if i < len(lines) - 1:
                        element.append(soup.new_tag('br'))

                replaced += 1

        # Get output as string
        output = str(soup)

        # Write to file
        out_file = output_path or file_path
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write(output)

        return {
            'success': True,
            'replaced': replaced,
            'total': len(translations),
            'output': out_file
        }

    except Exception as e:
        return {'error': str(e)}


def extract_inline(file_path: str) -> str:
    """
    Extract file content with translation markers for inline translation.

    This outputs the HTML with Japanese text clearly marked so Claude can
    translate in-place and return the full translated HTML.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        soup = BeautifulSoup(content, 'lxml-xml')

        # Process ruby elements to remove furigana
        for ruby in soup.find_all('ruby'):
            base_text = process_ruby(ruby)
            ruby.replace_with(base_text)

        return str(soup)

    except Exception as e:
        return f"Error: {e}"


def write_translated_content(file_path: str, translated_html: str, output_path: str = None) -> dict:
    """
    Write fully translated HTML content to file.
    """
    try:
        out_file = output_path or file_path
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write(translated_html)

        return {
            'success': True,
            'output': out_file,
            'size': len(translated_html)
        }

    except Exception as e:
        return {'error': str(e)}


def create_translation_template(file_path: str, glossary_path: str = None,
                                  chunk_size: int = 50) -> dict:
    """
    Create a template for efficient batch translation.

    For large files, splits into chunks with context overlap.
    Returns chunks that can be translated independently.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        data = extract_paragraphs(content)
        paragraphs = data['paragraphs']
        total = len(paragraphs)

        # Create chunks
        chunks = []
        for i in range(0, total, chunk_size):
            end = min(i + chunk_size, total)

            chunk_paragraphs = paragraphs[i:end]

            chunk = {
                'chunk_id': len(chunks),
                'range': f"{i}-{end}",
                'paragraphs': [
                    {'id': p['id'], 'jp': p['text'], 'tr': None}
                    for p in chunk_paragraphs
                ]
            }

            # Add context from previous chunk (last 3 paragraphs)
            if i > 0 and len(chunks) > 0:
                prev_chunk = chunks[-1]
                context = prev_chunk['paragraphs'][-3:]
                chunk['context'] = [
                    {'jp': c['jp'], 'tr': c.get('tr')}
                    for c in context
                ]

            chunks.append(chunk)

        result = {
            'file': file_path,
            'total_paragraphs': total,
            'chunk_size': chunk_size,
            'total_chunks': len(chunks),
            'chunks': chunks
        }

        # Add glossary
        if glossary_path and os.path.exists(glossary_path):
            with open(glossary_path, 'r', encoding='utf-8') as f:
                glossary = json.load(f)

            result['glossary'] = [
                {'jp': e['japanese'], 'tr': e['translation']}
                for e in glossary.get('entries', [])
                if e.get('translation')
            ][:50]

        return result

    except Exception as e:
        return {'error': str(e)}


def merge_chunk_translations(template_path: str, *chunk_files) -> dict:
    """
    Merge translated chunks back into a single translations file.
    """
    try:
        with open(template_path, 'r', encoding='utf-8') as f:
            template = json.load(f)

        all_translations = []

        for chunk_file in chunk_files:
            with open(chunk_file, 'r', encoding='utf-8') as f:
                chunk = json.load(f)

            if 'paragraphs' in chunk:
                all_translations.extend(chunk['paragraphs'])
            elif isinstance(chunk, list):
                all_translations.extend(chunk)

        return {
            'file': template.get('file'),
            'translations': all_translations
        }

    except Exception as e:
        return {'error': str(e)}


def resync_translations(translated_path, original_path, output_path=None):
    """
    Fix 'drifted' Japanese text in a translated JSON file by syncing it with the original.
    Often LLMs slightly modify the JP text during translation, which breaks exact matching.
    """
    try:
        with open(translated_path, 'r', encoding='utf-8') as f:
            translated_data = json.load(f)
        
        with open(original_path, 'r', encoding='utf-8') as f:
            original_data = json.load(f)
        
        # Build ID -> Original JP map
        if 'paragraphs' in original_data:
            orig_paragraphs = original_data['paragraphs']
        elif isinstance(original_data, list):
            orig_paragraphs = original_data
        else:
            return {'error': 'Invalid original file format'}
            
        orig_map = {p['id']: p['jp'] for p in orig_paragraphs}
        
        # Update translated paragraphs
        if 'paragraphs' in translated_data:
            trans_paragraphs = translated_data['paragraphs']
        elif isinstance(translated_data, list):
            trans_paragraphs = translated_data
        else:
            return {'error': 'Invalid translation file format'}
            
        fixed_count = 0
        for p in trans_paragraphs:
            pid = p.get('id')
            if pid is not None and pid in orig_map:
                if p['jp'] != orig_map[pid]:
                    p['jp'] = orig_map[pid]
                    fixed_count += 1
        
        # Save fixed version
        out_path = output_path or translated_path
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(translated_data, f, ensure_ascii=False, indent=2)
            
        return {
            'success': True,
            'fixed_count': fixed_count,
            'output': out_path
        }
    except Exception as e:
        return {'error': str(e)}


def main():
    parser = argparse.ArgumentParser(
        description='Batch EPUB translator for optimal performance',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Performance Tips:
  1. For files <100 paragraphs: Use 'extract' then translate all at once
  2. For files >100 paragraphs: Use 'template' to create chunks
  3. For fastest results: Use 'inline' mode with Write tool

Examples:
  # Extract all paragraphs for batch translation
  %(prog)s extract chapter.xhtml -o chapter_text.json -g glossary.json

  # Apply translations (writes entire file at once)
  %(prog)s apply chapter.xhtml -t chapter_translated.json

  # For large files, create chunked template
  %(prog)s template chapter.xhtml --chunk-size 50 -o chapter_template.json

  # Inline mode (removes ruby, outputs clean HTML for direct translation)
  %(prog)s inline chapter.xhtml
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command')

    # Extract command
    extract_p = subparsers.add_parser('extract', help='Extract paragraphs for batch translation')
    extract_p.add_argument('file', help='XHTML file')
    extract_p.add_argument('-o', '--output', help='Output JSON file')
    extract_p.add_argument('-g', '--glossary', help='Glossary file for reference')
    extract_p.add_argument('--start', type=int, default=0, help='Start paragraph ID')
    extract_p.add_argument('--end', type=int, help='End paragraph ID')

    # Apply command
    apply_p = subparsers.add_parser('apply', help='Apply batch translations')
    apply_p.add_argument('file', help='Original XHTML file')
    apply_p.add_argument('-t', '--translations', required=True, help='Translations JSON')
    apply_p.add_argument('-o', '--output', help='Output file (default: overwrite)')

    # Template command (for large files)
    template_p = subparsers.add_parser('template', help='Create chunked translation template')
    template_p.add_argument('file', help='XHTML file')
    template_p.add_argument('-o', '--output', help='Output JSON file')
    template_p.add_argument('-g', '--glossary', help='Glossary file')
    template_p.add_argument('--chunk-size', type=int, default=50, help='Paragraphs per chunk')

    # Inline command
    inline_p = subparsers.add_parser('inline', help='Output clean HTML for inline translation')
    inline_p.add_argument('file', help='XHTML file')
    inline_p.add_argument('-o', '--output', help='Output file')

    # Write command
    write_p = subparsers.add_parser('write', help='Write translated HTML content')
    write_p.add_argument('file', help='Target file path')
    write_p.add_argument('-c', '--content', help='File containing translated HTML')

    # Merge command
    merge_p = subparsers.add_parser('merge', help='Merge translated chunks')
    merge_p.add_argument('template', help='Original template file')
    merge_p.add_argument('chunks', nargs='+', help='Translated chunk files')
    merge_p.add_argument('-o', '--output', help='Output merged translations')

    # Resync command
    resync_p = subparsers.add_parser('resync', help='Resync drifted JP text in translated JSON')
    resync_p.add_argument('translated', help='Translated JSON file (to be fixed)')
    resync_p.add_argument('-s', '--source', required=True, help='Source/Original JSON file (with correct JP)')
    resync_p.add_argument('-o', '--output', help='Output file (default: overwrite translated)')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == 'extract':
        result = extract_for_translation(
            args.file, args.glossary, args.start, args.end
        )

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        output = json.dumps(result, ensure_ascii=False, indent=2)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(f"Extracted {len(result['paragraphs'])} paragraphs to {args.output}")
        else:
            print(output)

    elif args.command == 'apply':
        with open(args.translations, 'r', encoding='utf-8') as f:
            trans_data = json.load(f)

        # Handle different formats
        if 'paragraphs' in trans_data:
            translations = trans_data['paragraphs']
        elif 'translations' in trans_data:
            translations = trans_data['translations']
        elif isinstance(trans_data, list):
            translations = trans_data
        else:
            print("Error: Invalid translations format", file=sys.stderr)
            sys.exit(1)

        result = apply_batch_translation(args.file, translations, args.output)

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        print(f"Applied {result['replaced']}/{result['total']} translations")
        print(f"Output: {result['output']}")

    elif args.command == 'template':
        result = create_translation_template(
            args.file, args.glossary, args.chunk_size
        )

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        output = json.dumps(result, ensure_ascii=False, indent=2)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(f"Created template with {result['total_chunks']} chunks")
            print(f"Total paragraphs: {result['total_paragraphs']}")
        else:
            print(output)

    elif args.command == 'inline':
        result = extract_inline(args.file)

        if result.startswith('Error:'):
            print(result, file=sys.stderr)
            sys.exit(1)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"Wrote clean HTML to {args.output}")
        else:
            print(result)

    elif args.command == 'write':
        if args.content:
            with open(args.content, 'r', encoding='utf-8') as f:
                content = f.read()
        else:
            content = sys.stdin.read()

        result = write_translated_content(args.file, content)

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        print(f"Wrote {result['size']} bytes to {result['output']}")

    elif args.command == 'merge':
        result = merge_chunk_translations(args.template, *args.chunks)

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        output = json.dumps(result, ensure_ascii=False, indent=2)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(f"Merged {len(result['translations'])} translations")
        else:
            print(output)

    elif args.command == 'resync':
        result = resync_translations(args.translated, args.source, args.output)
        
        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)
            
        print(f"Fixed {result['fixed_count']} paragraphs with drifted text")
        print(f"Output: {result['output']}")


if __name__ == '__main__':
    main()
