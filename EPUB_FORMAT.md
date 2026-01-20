# EPUB 3.0 Format Reference

This document provides a reference for understanding EPUB structure, especially for Japanese ebooks.

## EPUB Structure Overview

An EPUB file is a ZIP archive with a specific structure:

```
book.epub (ZIP archive)
├── mimetype                     # Must be first, uncompressed
├── META-INF/
│   └── container.xml            # Points to OPF file location
├── OEBPS/                       # Content directory (name may vary)
│   ├── content.opf              # Package document (manifest, spine, metadata)
│   ├── toc.ncx                  # Navigation (EPUB 2) or nav.xhtml (EPUB 3)
│   ├── nav.xhtml                # Navigation document (EPUB 3)
│   ├── stylesheet.css           # Styling
│   ├── chapter1.xhtml           # Content files
│   ├── chapter2.xhtml
│   └── images/
│       └── cover.jpg
└── ...
```

## Key Files

### mimetype

Must contain exactly: `application/epub+zip`
- No newline at the end
- Must be the first file in the ZIP
- Must be stored uncompressed (no deflation)

### META-INF/container.xml

Points to the OPF file:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
```

### OPF File (Package Document)

The OPF file has three main sections:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId">

  <!-- Metadata: Book information -->
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="BookId">urn:uuid:12345</dc:identifier>
    <dc:title>本のタイトル</dc:title>
    <dc:language>ja</dc:language>
    <dc:creator>著者名</dc:creator>
    <meta property="dcterms:modified">2024-01-01T00:00:00Z</meta>
  </metadata>

  <!-- Manifest: All files in the EPUB -->
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="chapter1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
    <item id="style" href="stylesheet.css" media-type="text/css"/>
    <item id="cover" href="images/cover.jpg" media-type="image/jpeg" properties="cover-image"/>
  </manifest>

  <!-- Spine: Reading order -->
  <spine>
    <itemref idref="nav"/>
    <itemref idref="chapter1"/>
  </spine>

</package>
```

### XHTML Content Files

Content files use XHTML5 (XML-serialized HTML5):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ja">
<head>
  <title>Chapter Title</title>
  <link rel="stylesheet" type="text/css" href="stylesheet.css"/>
</head>
<body>
  <h1>第一章</h1>
  <p>本文のテキスト...</p>
</body>
</html>
```

## Japanese-Specific Elements

### Vertical Writing (縦書き)

Japanese ebooks often use vertical writing mode:

```css
/* In stylesheet.css */
body {
  writing-mode: vertical-rl;      /* Vertical, right-to-left */
  -webkit-writing-mode: vertical-rl;
  -epub-writing-mode: vertical-rl;
}

/* Page progression in OPF spine */
<spine page-progression-direction="rtl">
```

When translating to horizontal languages, consider:
- Changing `writing-mode` to `horizontal-tb`
- Updating `page-progression-direction` to `ltr`

### Ruby Annotations (ふりがな/振り仮名)

Ruby provides pronunciation guides above/beside kanji:

```xml
<ruby>
  漢字<rt>かんじ</rt>
</ruby>

<!-- With ruby base and text explicitly marked -->
<ruby>
  <rb>東京</rb><rt>とうきょう</rt>
</ruby>

<!-- Complex ruby with multiple bases -->
<ruby>
  <rb>日</rb><rb>本</rb><rt>に</rt><rt>ほん</rt>
</ruby>
```

**Ruby handling options for translation:**
1. **Remove entirely**: Keep only base text (漢字), discard reading (かんじ)
2. **Keep structure**: Translate base, remove or translate reading
3. **Convert to parenthetical**: 漢字(かんじ) → 漢字

### Emphasis Marks (圏点/傍点)

Japanese uses dots for emphasis instead of bold/italic:

```css
/* Emphasis dots above text (horizontal) or beside (vertical) */
.emphasis {
  text-emphasis: filled dot;
  -webkit-text-emphasis: filled dot;
}
```

```xml
<span class="emphasis">強調したいテキスト</span>
```

### Common CSS Classes in Japanese EPUBs

```css
.gothic { font-family: "Hiragino Kaku Gothic", sans-serif; }  /* Sans-serif */
.mincho { font-family: "Hiragino Mincho", serif; }            /* Serif */
.tcy { text-combine-upright: all; }                           /* Horizontal in vertical */
.em { text-emphasis: filled dot; }                            /* Emphasis dots */
.indent { text-indent: 1em; }                                 /* Paragraph indent */
```

## Navigation Files

### EPUB 3 Navigation (nav.xhtml)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>目次</title></head>
<body>
  <nav epub:type="toc">
    <h1>目次</h1>
    <ol>
      <li><a href="chapter1.xhtml">第一章</a></li>
      <li><a href="chapter2.xhtml">第二章</a></li>
    </ol>
  </nav>
</body>
</html>
```

### EPUB 2 NCX (toc.ncx)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="urn:uuid:12345"/>
  </head>
  <docTitle><text>本のタイトル</text></docTitle>
  <navMap>
    <navPoint id="ch1" playOrder="1">
      <navLabel><text>第一章</text></navLabel>
      <content src="chapter1.xhtml"/>
    </navPoint>
  </navMap>
</ncx>
```

## Media Types

Common media types in EPUB:

| Extension | Media Type |
|-----------|------------|
| .xhtml    | application/xhtml+xml |
| .html     | application/xhtml+xml |
| .css      | text/css |
| .jpg/.jpeg| image/jpeg |
| .png      | image/png |
| .gif      | image/gif |
| .svg      | image/svg+xml |
| .ttf      | font/ttf |
| .otf      | font/otf |
| .woff     | font/woff |
| .woff2    | font/woff2 |
| .ncx      | application/x-dtbncx+xml |

## Validation Requirements

For a valid EPUB:

1. **mimetype** must be first file, uncompressed, with exact content
2. **container.xml** must exist in META-INF/
3. **OPF file** must be valid XML with required metadata
4. **All referenced files** must exist and be listed in manifest
5. **Spine** must reference valid manifest items
6. **XHTML** must be well-formed XML

## Translation Considerations

When translating an EPUB:

1. **Preserve structure**: Keep all file paths and references intact
2. **Update metadata**:
   - Change `<dc:language>` from `ja` to target language code
   - Optionally translate `<dc:title>`, `<dc:creator>`, etc.
3. **Handle vertical writing**: Consider converting to horizontal for non-CJK targets
4. **Process ruby**: Decide on handling strategy (remove, convert, keep)
5. **Update navigation**: Translate TOC entries in nav.xhtml and/or toc.ncx
6. **Preserve CSS classes**: Keep existing styling infrastructure
7. **Maintain encoding**: Always use UTF-8
