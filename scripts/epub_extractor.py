#!/usr/bin/env python3
"""
EPUB Extractor - Analyze and extract EPUB contents for translation.

Usage:
    python epub_extractor.py "book.epub"     # Report size, structure and metadata

Extraction lives in run.py, which keeps its state outside the content tree.
"""

import argparse
import json
import os
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("Error: beautifulsoup4 is required. Install with: pip install beautifulsoup4 lxml")
    sys.exit(1)


# XML namespaces used in EPUB
NAMESPACES = {
    'container': 'urn:oasis:names:tc:opendocument:xmlns:container',
    'opf': 'http://www.idpf.org/2007/opf',
    'dc': 'http://purl.org/dc/elements/1.1/',
    'ncx': 'http://www.daisy.org/z3986/2005/ncx/',
}


def get_opf_path(epub_zip: zipfile.ZipFile) -> str:
    """Extract the path to the OPF file from container.xml."""
    try:
        container_xml = epub_zip.read('META-INF/container.xml')
        root = ET.fromstring(container_xml)
        rootfile = root.find('.//container:rootfile', NAMESPACES)
        if rootfile is not None:
            return rootfile.get('full-path')
    except Exception as e:
        print(f"Warning: Could not parse container.xml: {e}")
    return None


def parse_opf(epub_zip: zipfile.ZipFile, opf_path: str) -> dict:
    """Parse the OPF file and extract metadata and manifest."""
    opf_content = epub_zip.read(opf_path)
    root = ET.fromstring(opf_content)

    # Get the base directory of the OPF file
    opf_dir = os.path.dirname(opf_path)

    result = {
        'metadata': {},
        'manifest': {},
        'spine': [],
        'opf_path': opf_path,
        'opf_dir': opf_dir,
    }

    # Extract metadata
    metadata = root.find('opf:metadata', NAMESPACES)
    if metadata is not None:
        for child in metadata:
            tag = child.tag.split('}')[-1]  # Remove namespace
            if child.text:
                if tag in result['metadata']:
                    if isinstance(result['metadata'][tag], list):
                        result['metadata'][tag].append(child.text)
                    else:
                        result['metadata'][tag] = [result['metadata'][tag], child.text]
                else:
                    result['metadata'][tag] = child.text

    # Extract manifest
    manifest = root.find('opf:manifest', NAMESPACES)
    if manifest is not None:
        for item in manifest.findall('opf:item', NAMESPACES):
            item_id = item.get('id')
            href = item.get('href')
            media_type = item.get('media-type')
            properties = item.get('properties', '')

            # Construct full path relative to EPUB root
            full_path = os.path.normpath(os.path.join(opf_dir, href)) if opf_dir else href

            result['manifest'][item_id] = {
                'href': href,
                'full_path': full_path,
                'media_type': media_type,
                'properties': properties,
            }

    # Extract spine (reading order)
    spine = root.find('opf:spine', NAMESPACES)
    if spine is not None:
        result['page_progression'] = spine.get('page-progression-direction', 'ltr')
        for itemref in spine.findall('opf:itemref', NAMESPACES):
            idref = itemref.get('idref')
            result['spine'].append(idref)

    return result


def count_text_in_xhtml(content: bytes) -> dict:
    """Count characters and estimate tokens in XHTML content."""
    try:
        soup = BeautifulSoup(content, 'lxml')

        # Get all text content
        text = soup.get_text()

        # Count Japanese characters (hiragana, katakana, kanji)
        japanese_chars = sum(1 for c in text if '\u3040' <= c <= '\u309f' or  # Hiragana
                                                 '\u30a0' <= c <= '\u30ff' or  # Katakana
                                                 '\u4e00' <= c <= '\u9fff')    # CJK

        # Count ruby annotations
        ruby_count = len(soup.find_all('ruby'))

        return {
            'total_chars': len(text),
            'japanese_chars': japanese_chars,
            'ruby_annotations': ruby_count,
            'estimated_tokens': len(text) // 2,  # Rough estimate for Japanese
        }
    except Exception as e:
        return {'error': str(e)}


def analyze_epub(epub_path: str) -> dict:
    """Analyze EPUB structure and content without extracting."""
    if not os.path.exists(epub_path):
        return {'error': f'File not found: {epub_path}'}

    try:
        with zipfile.ZipFile(epub_path, 'r') as epub_zip:
            # Get OPF path
            opf_path = get_opf_path(epub_zip)
            if not opf_path:
                return {'error': 'Could not find OPF file in EPUB'}

            # Parse OPF
            opf_data = parse_opf(epub_zip, opf_path)

            # Analyze content files
            content_files = []
            total_stats = {
                'total_chars': 0,
                'japanese_chars': 0,
                'ruby_annotations': 0,
                'estimated_tokens': 0,
            }

            for item_id, item in opf_data['manifest'].items():
                if item['media_type'] == 'application/xhtml+xml':
                    try:
                        content = epub_zip.read(item['full_path'])
                        stats = count_text_in_xhtml(content)

                        file_info = {
                            'id': item_id,
                            'path': item['full_path'],
                            'in_spine': item_id in opf_data['spine'],
                            **stats
                        }
                        content_files.append(file_info)

                        if 'error' not in stats:
                            for key in total_stats:
                                total_stats[key] += stats.get(key, 0)
                    except Exception as e:
                        content_files.append({
                            'id': item_id,
                            'path': item['full_path'],
                            'error': str(e)
                        })

            # Sort by spine order
            spine_order = {id: i for i, id in enumerate(opf_data['spine'])}
            content_files.sort(key=lambda x: spine_order.get(x['id'], 999))

            return {
                'epub_path': epub_path,
                'opf_path': opf_path,
                'metadata': opf_data['metadata'],
                'page_progression': opf_data.get('page_progression', 'ltr'),
                'total_files': len(epub_zip.namelist()),
                'content_files': content_files,
                'totals': total_stats,
                'spine_order': opf_data['spine'],
            }

    except zipfile.BadZipFile:
        return {'error': 'Invalid EPUB file (not a valid ZIP archive)'}
    except Exception as e:
        return {'error': str(e)}


def print_analysis(analysis: dict):
    """Pretty print analysis results."""
    if 'error' in analysis:
        print(f"Error: {analysis['error']}")
        return

    print("\n" + "=" * 60)
    print("EPUB Analysis Report")
    print("=" * 60)

    # Metadata
    print("\n📖 Metadata:")
    print(f"  Title: {analysis['metadata'].get('title', 'Unknown')}")
    print(f"  Author: {analysis['metadata'].get('creator', 'Unknown')}")
    print(f"  Language: {analysis['metadata'].get('language', 'Unknown')}")
    print(f"  Page Direction: {analysis.get('page_progression', 'ltr')}")

    # Statistics
    totals = analysis['totals']
    print("\n📊 Statistics:")
    print(f"  Total files in EPUB: {analysis['total_files']}")
    print(f"  Content files (XHTML): {len(analysis['content_files'])}")
    print(f"  Total characters: {totals['total_chars']:,}")
    print(f"  Japanese characters: {totals['japanese_chars']:,}")
    print(f"  Ruby annotations: {totals['ruby_annotations']:,}")
    print(f"  Estimated tokens: {totals['estimated_tokens']:,}")

    # Content files
    print("\n📄 Content Files (in reading order):")
    for i, file_info in enumerate(analysis['content_files'], 1):
        if file_info.get('in_spine'):
            chars = file_info.get('total_chars', 0)
            jp_chars = file_info.get('japanese_chars', 0)
            ruby = file_info.get('ruby_annotations', 0)
            print(f"  {i}. {file_info['path']}")
            print(f"     Characters: {chars:,} (Japanese: {jp_chars:,}, Ruby: {ruby})")

    # Navigation files
    nav_files = [f for f in analysis['content_files'] if not f.get('in_spine')]
    if nav_files:
        print("\n📑 Navigation/Other Files:")
        for file_info in nav_files:
            print(f"  - {file_info['path']}")

    print("\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Analyze an EPUB: size, structure, metadata',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s "novel.epub"           # Report size, structure and metadata
  %(prog)s "novel.epub" --json    # Same, as JSON
        """
    )

    parser.add_argument('epub', help='Path to EPUB file')
    parser.add_argument('--json', action='store_true',
                        help='Output as JSON instead of formatted text')

    args = parser.parse_args()

    result = analyze_epub(args.epub)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_analysis(result)
    if 'error' in result:
        sys.exit(1)


if __name__ == '__main__':
    main()
