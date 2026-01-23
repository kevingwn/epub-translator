#!/usr/bin/env python3
"""
Metadata Translator - Translates OPF and Navigation documents.
"""

import argparse
import os
import sys
import re
from xml.etree import ElementTree as ET

def translate_opf(opf_path, target_lang='zh-TW', title=None, creator=None, publisher=None):
    """Translate metadata in the OPF file."""
    try:
        # Register namespaces
        ET.register_namespace('', 'http://www.idpf.org/2007/opf')
        ET.register_namespace('dc', 'http://purl.org/dc/elements/1.1/')
        ET.register_namespace('opf', 'http://www.idpf.org/2007/opf')
        
        tree = ET.parse(opf_path)
        root = tree.getroot()
        
        # Update package language
        root.set('{http://www.w3.org/XML/1998/namespace}lang', target_lang)
        
        ns = {
            'opf': 'http://www.idpf.org/2007/opf',
            'dc': 'http://purl.org/dc/elements/1.1/'
        }
        
        metadata = root.find('opf:metadata', ns)
        if metadata is not None:
            # Update dc:language
            lang_el = metadata.find('dc:language', ns)
            if lang_el is not None:
                lang_el.text = target_lang
            
            # Update dc:title
            if title:
                title_el = metadata.find('dc:title', ns)
                if title_el is not None:
                    title_el.text = title
                
                # Update file-as for title if it exists as a meta tag
                for meta in metadata.findall('opf:meta', ns):
                    if meta.get('property') == 'file-as' and meta.get('refines') == f"#{title_el.get('id')}":
                        meta.text = title
            
            # Update dc:creator
            if creator:
                creator_el = metadata.find('dc:creator', ns)
                if creator_el is not None:
                    creator_el.text = creator
                    
                # Update file-as for creator
                for meta in metadata.findall('opf:meta', ns):
                    if meta.get('property') == 'file-as' and meta.get('refines') == f"#{creator_el.get('id')}":
                        meta.text = creator

            # Update dc:publisher
            if publisher:
                pub_el = metadata.find('dc:publisher', ns)
                if pub_el is not None:
                    pub_el.text = publisher

        tree.write(opf_path, encoding='UTF-8', xml_declaration=True)
        return True
    except Exception as e:
        print(f"Error translating OPF: {e}")
        return False

def translate_nav(nav_path, translations):
    """
    Translate items in navigation-documents.xhtml or p-toc001.xhtml.
    translations: dict of {original_text: translated_text}
    """
    try:
        with open(nav_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Simple string replacement for navigation items
        # This is often safer than full XML parsing for EPUB XHTML which can have complex namespaces
        new_content = content
        for orig, trans in translations.items():
            # Use regex to match text nodes only, avoiding tag attributes if possible
            # But simple replacement is usually fine for these small files
            new_content = new_content.replace(orig, trans)
            
        # Update language
        new_content = re.sub(r'xml:lang="ja"', f'xml:lang="zh-TW"', new_content)
        new_content = re.sub(r'xml:lang="zh-CN"', f'xml:lang="zh-TW"', new_content)

        if new_content != content:
            with open(nav_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            return True
        return False
    except Exception as e:
        print(f"Error translating Nav: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description='Translate EPUB metadata')
    parser.add_argument('--opf', help='Path to OPF file')
    parser.add_argument('--nav', help='Path to Navigation documents (XHTML)')
    parser.add_argument('--lang', default='zh-TW', help='Target language code')
    parser.add_argument('--title', help='Translated title')
    parser.add_argument('--creator', help='Translated creator/author')
    parser.add_argument('--publisher', help='Translated publisher')
    parser.add_argument('--strings', nargs='+', help='Key=Value pairs for string replacement in NAV')

    args = parser.parse_args()

    if args.opf:
        if translate_opf(args.opf, args.lang, args.title, args.creator, args.publisher):
            print(f"Successfully updated OPF: {args.opf}")

    if args.nav and args.strings:
        trans_dict = {}
        for s in args.strings:
            if '=' in s:
                k, v = s.split('=', 1)
                trans_dict[k] = v
        
        if translate_nav(args.nav, trans_dict):
            print(f"Successfully updated Nav: {args.nav}")

if __name__ == '__main__':
    main()
