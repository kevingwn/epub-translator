#!/usr/bin/env python3
"""
Merge parallel translation chunks back into a single file.

Usage:
    python merge_parallel.py chunks/ -o chapter_translated.json

This reads all chunk_*_translated.json files from the chunks directory
and merges them into a single translations file.
"""

import argparse
import glob
import json
import os
import sys


def merge_chunks(work_dir: str, output_file: str = None) -> dict:
    """
    Merge all translated chunks into a single file.
    """
    # Load manifest
    manifest_path = os.path.join(work_dir, 'manifest.json')
    if not os.path.exists(manifest_path):
        return {'error': f'Manifest not found: {manifest_path}'}

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    # Collect translations from all chunks
    all_paragraphs = []
    completed = 0
    partial = 0
    missing = []

    for chunk_info in manifest['chunks']:
        # Look for translated file
        translated_filename = chunk_info['output_filename']
        translated_path = os.path.join(work_dir, translated_filename)

        # Also check for original filename with _translated suffix
        alt_filename = chunk_info['filename'].replace('.json', '_translated.json')
        alt_path = os.path.join(work_dir, alt_filename)

        # Try both paths
        chunk_path = None
        if os.path.exists(translated_path):
            chunk_path = translated_path
        elif os.path.exists(alt_path):
            chunk_path = alt_path

        if not chunk_path:
            missing.append(chunk_info['chunk_id'])
            print(f"⚠️  Chunk {chunk_info['chunk_id']} not found: {translated_filename}", file=sys.stderr)
            continue

        # Load chunk
        with open(chunk_path, 'r', encoding='utf-8') as f:
            chunk_data = json.load(f)

        paragraphs = chunk_data.get('paragraphs', [])

        # Count translated
        translated_count = sum(1 for p in paragraphs if p.get('tr'))

        if translated_count == 0:
            missing.append(chunk_info['chunk_id'])
            print(f"⚠️  Chunk {chunk_info['chunk_id']} has no translations", file=sys.stderr)
        elif translated_count < len(paragraphs):
            partial += 1
            print(f"⚠️  Chunk {chunk_info['chunk_id']}: {translated_count}/{len(paragraphs)} translated",
                  file=sys.stderr)
        else:
            completed += 1

        all_paragraphs.extend(paragraphs)

    if not all_paragraphs:
        return {'error': 'No translations found in any chunk'}

    # Sort by ID
    all_paragraphs.sort(key=lambda p: p['id'])

    # Create merged result
    merged = {
        'file': manifest['source_file'],
        'total_paragraphs': manifest['total_paragraphs'],
        'paragraphs': all_paragraphs
    }

    # Determine output path
    if not output_file:
        output_file = os.path.join(work_dir, 'merged_translations.json')

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    # Count actual translations
    total_translated = sum(1 for p in all_paragraphs if p.get('tr'))

    return {
        'success': True,
        'output': output_file,
        'total_paragraphs': len(all_paragraphs),
        'translated': total_translated,
        'completed_chunks': completed,
        'partial_chunks': partial,
        'missing_chunks': missing,
        'total_chunks': manifest['num_chunks']
    }


def check_status(work_dir: str) -> dict:
    """
    Check translation status without merging.
    """
    manifest_path = os.path.join(work_dir, 'manifest.json')
    if not os.path.exists(manifest_path):
        return {'error': f'Manifest not found: {manifest_path}'}

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    status = {
        'source_file': manifest['source_file'],
        'total_paragraphs': manifest['total_paragraphs'],
        'num_chunks': manifest['num_chunks'],
        'chunks': []
    }

    total_translated = 0

    for chunk_info in manifest['chunks']:
        chunk_status = {
            'id': chunk_info['chunk_id'],
            'range': chunk_info['range'],
            'expected': chunk_info['paragraphs']
        }

        # Check for translated file
        translated_path = os.path.join(work_dir, chunk_info['output_filename'])
        alt_path = os.path.join(work_dir, chunk_info['filename'].replace('.json', '_translated.json'))

        chunk_path = None
        if os.path.exists(translated_path):
            chunk_path = translated_path
        elif os.path.exists(alt_path):
            chunk_path = alt_path

        if not chunk_path:
            chunk_status['status'] = 'pending'
            chunk_status['translated'] = 0
        else:
            with open(chunk_path, 'r', encoding='utf-8') as f:
                chunk_data = json.load(f)

            paragraphs = chunk_data.get('paragraphs', [])
            translated = sum(1 for p in paragraphs if p.get('tr'))
            total_translated += translated

            chunk_status['translated'] = translated
            if translated == 0:
                chunk_status['status'] = 'pending'
            elif translated < len(paragraphs):
                chunk_status['status'] = 'partial'
            else:
                chunk_status['status'] = 'complete'

        status['chunks'].append(chunk_status)

    status['total_translated'] = total_translated
    status['percent'] = f"{total_translated / manifest['total_paragraphs'] * 100:.1f}%"

    return status


def main():
    parser = argparse.ArgumentParser(
        description='Merge parallel translation chunks',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Check status
    %(prog)s chunks/ --status

    # Merge all chunks
    %(prog)s chunks/ -o chapter_translated.json

    # Apply merged translations
    python batch_translator.py apply chapter.xhtml -t chapter_translated.json
        """
    )

    parser.add_argument('work_dir', help='Directory containing chunk files')
    parser.add_argument('-o', '--output', help='Output merged translations file')
    parser.add_argument('--status', action='store_true', help='Show status only, do not merge')

    args = parser.parse_args()

    if args.status:
        result = check_status(args.work_dir)

        if 'error' in result:
            print(f"Error: {result['error']}", file=sys.stderr)
            sys.exit(1)

        print(f"\n{'='*70}")
        print(f"Translation Status: {result['source_file']}")
        print(f"{'='*70}")
        print(f"Total paragraphs: {result['total_paragraphs']}")
        print(f"Translated: {result['total_translated']} ({result['percent']})")
        print(f"Chunks: {result['num_chunks']}")
        print(f"\n{'ID':<6} {'Range':<15} {'Progress':<20} {'Status':<10}")
        print(f"{'-'*60}")

        for chunk in result['chunks']:
            icon = {'complete': '✅', 'partial': '⚠️ ', 'pending': '⏳'}.get(chunk['status'], '?')
            progress = f"{chunk['translated']}/{chunk['expected']}"
            print(f"{chunk['id']:<6} {chunk['range']:<15} {progress:<20} {icon} {chunk['status']}")

        return

    # Merge
    result = merge_chunks(args.work_dir, args.output)

    if 'error' in result:
        print(f"Error: {result['error']}", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"✅ Merge complete!")
    print(f"{'='*60}")
    print(f"Output: {result['output']}")
    print(f"Total paragraphs: {result['total_paragraphs']}")
    print(f"Translated: {result['translated']}")
    print(f"Chunks: {result['completed_chunks']} complete, {result['partial_chunks']} partial")

    if result['missing_chunks']:
        print(f"⚠️  Missing chunks: {result['missing_chunks']}")

    print(f"\nNext step - Apply translations:")
    print(f"  python batch_translator.py apply <original.xhtml> -t {result['output']}")
    print()


if __name__ == '__main__':
    main()
