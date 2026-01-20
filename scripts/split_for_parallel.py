#!/usr/bin/env python3
"""
Split XHTML file into chunks for parallel translation.

This script automates the process of splitting a large file into
separate chunk files that can be translated by parallel agents.

Usage:
    python split_for_parallel.py chapter.xhtml -c 100 -g glossary.json -o chunks/

This creates:
    chunks/chunk_000.json  (paragraphs 0-99)
    chunks/chunk_001.json  (paragraphs 100-199)
    chunks/chunk_002.json  (paragraphs 200-299)
    ...
    chunks/manifest.json   (metadata for merging)
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Import from batch_translator
script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, script_dir)

try:
    from batch_translator import extract_paragraphs
except ImportError:
    print("Error: batch_translator.py must be in the same directory", file=sys.stderr)
    sys.exit(1)


def split_file(file_path: str, output_dir: str, chunk_size: int = 100,
               glossary_path: str = None) -> dict:
    """
    Split a file into chunks for parallel translation.
    """
    # Read file
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Extract paragraphs
    data = extract_paragraphs(content)
    paragraphs = data['paragraphs']
    total = len(paragraphs)

    if total == 0:
        return {'error': 'No paragraphs found in file'}

    # Load glossary
    glossary = None
    if glossary_path and os.path.exists(glossary_path):
        with open(glossary_path, 'r', encoding='utf-8') as f:
            glossary_data = json.load(f)
            glossary = [
                {'jp': e['japanese'], 'tr': e['translation']}
                for e in glossary_data.get('entries', [])
                if e.get('translation')
            ][:50]

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Calculate number of chunks
    num_chunks = (total + chunk_size - 1) // chunk_size

    chunks_info = []

    for chunk_id in range(num_chunks):
        start = chunk_id * chunk_size
        end = min(start + chunk_size, total)

        chunk_paragraphs = paragraphs[start:end]

        # Create chunk data
        chunk_data = {
            'source_file': file_path,
            'chunk_id': chunk_id,
            'range': {'start': start, 'end': end},
            'total_paragraphs': len(chunk_paragraphs),
            'paragraphs': [
                {
                    'id': p['id'],
                    'jp': p['text'],
                    'tr': None
                }
                for p in chunk_paragraphs
            ]
        }

        # Add glossary
        if glossary:
            chunk_data['glossary'] = glossary

        # Add context from previous paragraphs (for continuity)
        if start > 0:
            context_start = max(0, start - 3)
            context_paras = paragraphs[context_start:start]
            chunk_data['context_before'] = [
                {'id': p['id'], 'jp': p['text']}
                for p in context_paras
            ]

        # Write chunk file
        chunk_filename = f"chunk_{chunk_id:03d}.json"
        chunk_path = os.path.join(output_dir, chunk_filename)

        with open(chunk_path, 'w', encoding='utf-8') as f:
            json.dump(chunk_data, f, ensure_ascii=False, indent=2)

        chunks_info.append({
            'chunk_id': chunk_id,
            'filename': chunk_filename,
            'output_filename': f"chunk_{chunk_id:03d}_translated.json",
            'range': f"{start}-{end}",
            'paragraphs': len(chunk_paragraphs)
        })

    # Create manifest
    manifest = {
        'source_file': file_path,
        'total_paragraphs': total,
        'chunk_size': chunk_size,
        'num_chunks': num_chunks,
        'chunks': chunks_info
    }

    manifest_path = os.path.join(output_dir, 'manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    return {
        'success': True,
        'output_dir': output_dir,
        'num_chunks': num_chunks,
        'total_paragraphs': total,
        'chunks': chunks_info
    }


def main():
    parser = argparse.ArgumentParser(
        description='Split XHTML file into chunks for parallel translation',
        epilog="""
Example:
    %(prog)s chapter.xhtml -c 100 -g glossary.json -o chunks/

After splitting, launch parallel agents to translate each chunk:
    Agent 1: Read chunks/chunk_000.json → Write chunks/chunk_000_translated.json
    Agent 2: Read chunks/chunk_001.json → Write chunks/chunk_001_translated.json
    ...

Then merge results:
    python batch_translator.py merge manifest.json chunk_*_translated.json -o final.json
        """
    )

    parser.add_argument('file', help='XHTML file to split')
    parser.add_argument('-o', '--output-dir', required=True, help='Output directory for chunks')
    parser.add_argument('-c', '--chunk-size', type=int, default=100,
                        help='Paragraphs per chunk (default: 100)')
    parser.add_argument('-g', '--glossary', help='Glossary file to include in each chunk')

    args = parser.parse_args()

    result = split_file(args.file, args.output_dir, args.chunk_size, args.glossary)

    if 'error' in result:
        print(f"Error: {result['error']}", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"✅ File split into {result['num_chunks']} chunks")
    print(f"{'='*60}")
    print(f"Source: {args.file}")
    print(f"Total paragraphs: {result['total_paragraphs']}")
    print(f"Chunk size: {args.chunk_size}")
    print(f"Output directory: {result['output_dir']}")
    print(f"\nChunks created:")

    for chunk in result['chunks']:
        print(f"  {chunk['filename']:20} paragraphs {chunk['range']:12} ({chunk['paragraphs']} items)")

    print(f"\n{'='*60}")
    print("NEXT STEPS - Launch parallel agents:")
    print(f"{'='*60}")

    for chunk in result['chunks']:
        print(f"  Agent {chunk['chunk_id']}: Translate {chunk['filename']} → {chunk['output_filename']}")

    print(f"\nThen merge with:")
    print(f"  python batch_translator.py merge \\")
    print(f"    {result['output_dir']}/manifest.json \\")
    print(f"    {result['output_dir']}/chunk_*_translated.json \\")
    print(f"    -o final_translated.json")
    print()


if __name__ == '__main__':
    main()
