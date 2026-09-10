#!/usr/bin/env python3
"""
Shared text-node traversal for EPUB XHTML.

This module exists so that extraction and application walk the document
*identically*. Paragraph ids are positions in `iter_translatable()`, so they
mean the same thing on both sides by construction.

Previously extract skipped empty elements before numbering while apply
enumerated every element, which silently shifted every paragraph after the
first blank `<p>` (Japanese novels use `<p><br/></p>` as a scene break).
Never reintroduce a second traversal.
"""

from bs4 import BeautifulSoup, NavigableString, Comment

# Elements that carry translatable prose.
TEXT_TAGS = ['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'figcaption']

# Inline elements whose text belongs to the parent paragraph.
INLINE_TAGS = ['span', 'em', 'strong', 'b', 'i', 'a', 'sub', 'sup']

FULLWIDTH_SPACE = '　'


def parse(content: str) -> BeautifulSoup:
    """Parse XHTML preserving namespaces and self-closing tags."""
    return BeautifulSoup(content, 'lxml-xml')


def process_ruby(element) -> str:
    """Extract the base text of a <ruby>, dropping <rt>/<rp> readings.

    The reading is not lost to the pipeline: ruby_index.py records it
    separately so the translator can still see how a name is pronounced.
    """
    parts = []
    for child in element.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif child.name in ('rt', 'rp'):
            continue
        else:
            parts.append(child.get_text())
    return ''.join(parts).strip()


def get_text(element) -> str:
    """Plain text of a block element, with <br/> as newline and ruby flattened."""
    parts = []
    for child in element.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif child.name == 'ruby':
            parts.append(process_ruby(child))
        elif child.name == 'br':
            parts.append('\n')
        elif child.name in INLINE_TAGS:
            parts.append(get_text(child))
    return ''.join(parts)


def is_translatable(text: str) -> bool:
    """A block is translatable if it holds anything but whitespace.

    str.strip() already removes U+3000, so scene-break spacers
    (`<p><br/></p>`, `<p>　</p>`) fall out here.
    """
    return bool(text.strip())


def iter_translatable(soup):
    """Yield (id, element, text) for every translatable block, in document order.

    `id` counts translatable blocks only, so it is stable across extract and
    apply. This is the single traversal both directions must use.
    """
    n = 0
    for element in soup.find_all(TEXT_TAGS):
        text = get_text(element)
        if not is_translatable(text):
            continue
        yield n, element, text.strip()
        n += 1


def set_text(soup, element, translation: str):
    """Replace an element's children with the translated text.

    Preserves a leading full-width indent if the original had one, and turns
    embedded newlines back into <br/>.
    """
    leading = FULLWIDTH_SPACE if element.get_text().startswith(FULLWIDTH_SPACE) else ''

    element.clear()
    lines = translation.split('\n')
    for i, line in enumerate(lines):
        if i > 0:
            element.append(soup.new_tag('br'))
        element.append(NavigableString(leading + line if i == 0 else line))
