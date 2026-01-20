#!/usr/bin/env python3
"""
EPUB Assembler - Validate and reassemble translated EPUB files.

Creates a valid EPUB with proper mimetype handling and structure validation.

Usage:
    python epub_assembler.py ./epub_work --output "translated.epub"
    python epub_assembler.py ./epub_work --validate-only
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


# XML namespaces
NAMESPACES = {
    'container': 'urn:oasis:names:tc:opendocument:xmlns:container',
    'opf': 'http://www.idpf.org/2007/opf',
    'dc': 'http://purl.org/dc/elements/1.1/',
}


def validate_epub_structure(work_dir: str) -> dict:
    """Validate that all required EPUB components exist and are valid."""
    errors = []
    warnings = []

    # Check mimetype file
    mimetype_path = os.path.join(work_dir, 'mimetype')
    if not os.path.exists(mimetype_path):
        errors.append("Missing mimetype file")
    else:
        with open(mimetype_path, 'r', encoding='utf-8') as f:
            content = f.read()
            if content != 'application/epub+zip':
                errors.append(f"Invalid mimetype content: '{content}'")

    # Check META-INF/container.xml
    container_path = os.path.join(work_dir, 'META-INF', 'container.xml')
    if not os.path.exists(container_path):
        errors.append("Missing META-INF/container.xml")
    else:
        try:
            tree = ET.parse(container_path)
            root = tree.getroot()
            rootfile = root.find('.//container:rootfile', NAMESPACES)
            if rootfile is None:
                errors.append("container.xml: Missing rootfile element")
            else:
                opf_path = rootfile.get('full-path')
                if not opf_path:
                    errors.append("container.xml: rootfile missing full-path attribute")
                elif not os.path.exists(os.path.join(work_dir, opf_path)):
                    errors.append(f"container.xml: OPF file not found: {opf_path}")
        except ET.ParseError as e:
            errors.append(f"container.xml: XML parse error - {e}")

    # Check OPF file
    opf_path = find_opf_path(work_dir)
    if opf_path:
        full_opf_path = os.path.join(work_dir, opf_path)
        try:
            tree = ET.parse(full_opf_path)
            root = tree.getroot()

            # Check required metadata
            metadata = root.find('opf:metadata', NAMESPACES)
            if metadata is None:
                errors.append("OPF: Missing metadata element")
            else:
                identifier = metadata.find('dc:identifier', NAMESPACES)
                title = metadata.find('dc:title', NAMESPACES)
                language = metadata.find('dc:language', NAMESPACES)

                if identifier is None:
                    errors.append("OPF: Missing dc:identifier")
                if title is None:
                    warnings.append("OPF: Missing dc:title")
                if language is None:
                    warnings.append("OPF: Missing dc:language")

            # Check manifest
            manifest = root.find('opf:manifest', NAMESPACES)
            if manifest is None:
                errors.append("OPF: Missing manifest element")
            else:
                opf_dir = os.path.dirname(full_opf_path)
                for item in manifest.findall('opf:item', NAMESPACES):
                    href = item.get('href')
                    if href:
                        item_path = os.path.normpath(os.path.join(opf_dir, href))
                        if not os.path.exists(item_path):
                            warnings.append(f"OPF: Referenced file not found: {href}")

            # Check spine
            spine = root.find('opf:spine', NAMESPACES)
            if spine is None:
                errors.append("OPF: Missing spine element")

        except ET.ParseError as e:
            errors.append(f"OPF: XML parse error - {e}")

    # Validate XHTML files
    xhtml_errors = validate_xhtml_files(work_dir, opf_path)
    warnings.extend(xhtml_errors)

    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
    }


def find_opf_path(work_dir: str) -> str:
    """Find the OPF file path from container.xml."""
    container_path = os.path.join(work_dir, 'META-INF', 'container.xml')
    if not os.path.exists(container_path):
        return None

    try:
        tree = ET.parse(container_path)
        root = tree.getroot()
        rootfile = root.find('.//container:rootfile', NAMESPACES)
        if rootfile is not None:
            return rootfile.get('full-path')
    except:
        pass

    return None


def validate_xhtml_files(work_dir: str, opf_path: str) -> list:
    """Validate that all XHTML files are well-formed."""
    warnings = []

    if not opf_path:
        return warnings

    full_opf_path = os.path.join(work_dir, opf_path)
    try:
        tree = ET.parse(full_opf_path)
        root = tree.getroot()
        manifest = root.find('opf:manifest', NAMESPACES)

        if manifest is None:
            return warnings

        opf_dir = os.path.dirname(full_opf_path)

        for item in manifest.findall('opf:item', NAMESPACES):
            media_type = item.get('media-type')
            if media_type == 'application/xhtml+xml':
                href = item.get('href')
                if href:
                    item_path = os.path.normpath(os.path.join(opf_dir, href))
                    if os.path.exists(item_path):
                        try:
                            with open(item_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            # Try parsing as XML
                            ET.fromstring(content)
                        except ET.ParseError as e:
                            warnings.append(f"XHTML parse error in {href}: {e}")
                        except Exception as e:
                            warnings.append(f"Error reading {href}: {e}")

    except:
        pass

    return warnings


def update_opf_language(work_dir: str, target_language: str) -> dict:
    """Update the language code in the OPF file."""
    opf_path = find_opf_path(work_dir)
    if not opf_path:
        return {'error': 'Could not find OPF file'}

    full_opf_path = os.path.join(work_dir, opf_path)

    try:
        # Register namespaces to preserve them
        ET.register_namespace('', 'http://www.idpf.org/2007/opf')
        ET.register_namespace('dc', 'http://purl.org/dc/elements/1.1/')

        tree = ET.parse(full_opf_path)
        root = tree.getroot()

        metadata = root.find('opf:metadata', NAMESPACES)
        if metadata is not None:
            language = metadata.find('dc:language', NAMESPACES)
            if language is not None:
                old_lang = language.text
                language.text = target_language

                tree.write(full_opf_path, encoding='UTF-8', xml_declaration=True)

                return {
                    'success': True,
                    'old_language': old_lang,
                    'new_language': target_language,
                }
            else:
                return {'error': 'No dc:language element found in OPF'}
        else:
            return {'error': 'No metadata element found in OPF'}

    except Exception as e:
        return {'error': str(e)}


def create_epub(work_dir: str, output_path: str) -> dict:
    """Create an EPUB file from the working directory."""
    try:
        # Validate first
        validation = validate_epub_structure(work_dir)
        if not validation['valid']:
            return {
                'error': 'Validation failed',
                'validation_errors': validation['errors'],
            }

        # Create the EPUB (ZIP file)
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as epub:
            # mimetype must be first and uncompressed
            mimetype_path = os.path.join(work_dir, 'mimetype')
            epub.write(mimetype_path, 'mimetype', compress_type=zipfile.ZIP_STORED)

            # Add all other files
            for root, dirs, files in os.walk(work_dir):
                # Skip manifest.json (our tracking file)
                for file in files:
                    if file == 'manifest.json':
                        continue
                    if file == 'mimetype':
                        continue  # Already added

                    file_path = os.path.join(root, file)
                    arc_name = os.path.relpath(file_path, work_dir)

                    epub.write(file_path, arc_name)

        # Get file size
        file_size = os.path.getsize(output_path)

        return {
            'success': True,
            'output_path': output_path,
            'file_size': file_size,
            'file_size_mb': round(file_size / (1024 * 1024), 2),
            'warnings': validation['warnings'],
        }

    except Exception as e:
        return {'error': str(e)}


def print_validation(result: dict):
    """Pretty print validation results."""
    print("\n" + "=" * 60)
    print("EPUB Validation Results")
    print("=" * 60)

    if result['valid']:
        print("\n✅ EPUB structure is valid")
    else:
        print("\n❌ EPUB structure has errors")

    if result['errors']:
        print("\n🔴 Errors:")
        for error in result['errors']:
            print(f"   • {error}")

    if result['warnings']:
        print("\n🟡 Warnings:")
        for warning in result['warnings']:
            print(f"   • {warning}")

    print("\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Validate and assemble translated EPUB files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s ./epub_work --validate-only                  # Validate only
  %(prog)s ./epub_work --output "translated.epub"       # Create EPUB
  %(prog)s ./epub_work -o out.epub --language zh-Hant   # Update language and create
        """
    )

    parser.add_argument('work_dir', help='Working directory with extracted EPUB')
    parser.add_argument('--output', '-o', help='Output EPUB file path')
    parser.add_argument('--validate-only', '-v', action='store_true',
                        help='Only validate, do not create EPUB')
    parser.add_argument('--language', '-l', help='Update target language in OPF')
    parser.add_argument('--json', action='store_true', help='Output as JSON')

    args = parser.parse_args()

    if not os.path.isdir(args.work_dir):
        print(f"Error: Directory not found: {args.work_dir}")
        sys.exit(1)

    # Update language if specified
    if args.language:
        result = update_opf_language(args.work_dir, args.language)
        if 'error' in result:
            print(f"Error updating language: {result['error']}")
            sys.exit(1)
        elif not args.json:
            print(f"✅ Updated language: {result['old_language']} → {result['new_language']}")

    # Validate or create EPUB
    if args.validate_only:
        result = validate_epub_structure(args.work_dir)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_validation(result)
            sys.exit(0 if result['valid'] else 1)

    elif args.output:
        result = create_epub(args.work_dir, args.output)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif 'error' in result:
            print(f"\n❌ Failed to create EPUB: {result['error']}")
            if 'validation_errors' in result:
                print("\nValidation errors:")
                for error in result['validation_errors']:
                    print(f"   • {error}")
            sys.exit(1)
        else:
            print(f"\n✅ EPUB created successfully!")
            print(f"   Output: {result['output_path']}")
            print(f"   Size: {result['file_size_mb']} MB")

            if result['warnings']:
                print("\n⚠️ Warnings:")
                for warning in result['warnings']:
                    print(f"   • {warning}")

    else:
        # Default to validation
        result = validate_epub_structure(args.work_dir)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_validation(result)


if __name__ == '__main__':
    main()
