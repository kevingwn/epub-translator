---
name: epub-translator
description: Translate Japanese novels in EPUB format to a target language while preserving formatting, structure, and styling
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Glob
  - Grep
---

# Japanese EPUB Translator

This skill translates Japanese novels in EPUB format to a target language (default: Traditional Chinese) while preserving all formatting, structure, and styling.

## Quick Start

### 1. Install Dependencies

```bash
pip install beautifulsoup4 lxml
```

### 2. Basic Usage

To translate an EPUB file:

```bash
# Analyze the EPUB first
python .claude/skills/epub-translator/scripts/epub_extractor.py --analyze "path/to/book.epub"

# Extract and prepare for translation
python .claude/skills/epub-translator/scripts/epub_extractor.py "path/to/book.epub" --output-dir ./work

# Translate (Claude will do this interactively)
# See workflow below

# Assemble final EPUB
python .claude/skills/epub-translator/scripts/epub_assembler.py ./work --output "translated_book.epub"
```

## Performance Optimization

**IMPORTANT**: For optimal performance, use the batch translation workflow instead of line-by-line editing.

### Why Batch Translation is Faster

The original segment-by-segment approach makes hundreds of Edit tool calls per file, which is very slow. The batch approach:
1. Extracts all text to JSON in one call
2. Claude translates all paragraphs at once
3. Writes the entire file back in one call

This reduces tool calls from ~500 to ~3 per file.

### Batch Translation Workflow (Recommended)

```bash
# 1. Extract paragraphs for batch translation
python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/item/xhtml/chapter.xhtml" \
  -g glossary.json \
  -o chapter_batch.json

# 2. Claude translates all paragraphs in the JSON
# (modify the 'tr' field for each paragraph)

# 3. Apply all translations at once
python .claude/skills/epub-translator/scripts/batch_translator.py apply \
  "./epub_work/item/xhtml/chapter.xhtml" \
  -t chapter_translated.json
```

### For Very Large Files (Parallel Agents)

**IMPORTANT**: When using parallel agents, each agent MUST write to a SEPARATE file to avoid conflicts.

#### Step 1: Split file into chunks BEFORE launching agents

```bash
# Extract all paragraphs first
python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/item/xhtml/large_chapter.xhtml" \
  -g glossary.json \
  -o chapter_full.json

# Then split into separate chunk files (100 paragraphs each)
python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/item/xhtml/large_chapter.xhtml" \
  --start 0 --end 100 -g glossary.json -o chunk_000.json

python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/item/xhtml/large_chapter.xhtml" \
  --start 100 --end 200 -g glossary.json -o chunk_001.json

python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/item/xhtml/large_chapter.xhtml" \
  --start 200 --end 300 -g glossary.json -o chunk_002.json

# Continue for all chunks...
```

#### Step 2: Launch parallel agents - each translates ONE chunk file

```
Agent 1: Translate chunk_000.json → Save as chunk_000_translated.json
Agent 2: Translate chunk_001.json → Save as chunk_001_translated.json
Agent 3: Translate chunk_002.json → Save as chunk_002_translated.json
```

**CRITICAL**: Each agent must:
- Read ONLY its assigned chunk file (e.g., `chunk_001.json`)
- Write ONLY to its own output file (e.g., `chunk_001_translated.json`)
- NEVER write to a shared file

#### Step 3: Merge all translated chunks

```bash
python .claude/skills/epub-translator/scripts/batch_translator.py merge \
  chapter_full.json \
  chunk_000_translated.json chunk_001_translated.json chunk_002_translated.json \
  -o chapter_translated.json
```

#### Step 4: Apply merged translations

```bash
python .claude/skills/epub-translator/scripts/batch_translator.py apply \
  "./epub_work/item/xhtml/large_chapter.xhtml" \
  -t chapter_translated.json
```

### Why Parallel Agents Fail Without Chunking

❌ **WRONG** - Multiple agents writing to same file:
```
Agent 1 → chapter_translated.json  ← CONFLICT!
Agent 2 → chapter_translated.json  ← OVERWRITES Agent 1!
Agent 3 → chapter_translated.json  ← OVERWRITES Agent 2!
```

✅ **CORRECT** - Each agent writes to separate file:
```
Agent 1 → chunk_000_translated.json  (paragraphs 0-99)
Agent 2 → chunk_001_translated.json  (paragraphs 100-199)
Agent 3 → chunk_002_translated.json  (paragraphs 200-299)
         ↓ merge step
    chapter_translated.json (final combined result)
```

### Inline Mode (Fastest for Small Files)

For files under ~200 paragraphs, the fastest approach is inline translation:

```bash
# Output clean HTML (ruby removed)
python .claude/skills/epub-translator/scripts/batch_translator.py inline \
  "./epub_work/item/xhtml/chapter.xhtml" -o chapter_clean.html

# Claude reads the HTML, translates all text in-place,
# then uses Write tool to save the translated HTML directly
```

## Parallel Translation Workflow (For Large Files)

For files with 200+ paragraphs, use parallel agents for faster translation:

### Quick Start - Parallel Translation

```bash
# 1. Split file into chunks (100 paragraphs each)
python .claude/skills/epub-translator/scripts/split_for_parallel.py \
  "./epub_work/item/xhtml/chapter.xhtml" \
  -c 100 -g glossary.json -o ./chunks/

# 2. Launch parallel agents (each translates ONE chunk)
#    Agent 0: Read chunks/chunk_000.json → Write chunks/chunk_000_translated.json
#    Agent 1: Read chunks/chunk_001.json → Write chunks/chunk_001_translated.json
#    Agent 2: Read chunks/chunk_002.json → Write chunks/chunk_002_translated.json

# 3. Check progress
python .claude/skills/epub-translator/scripts/merge_parallel.py ./chunks/ --status

# 4. Merge all translated chunks
python .claude/skills/epub-translator/scripts/merge_parallel.py ./chunks/ -o chapter_translated.json

# 5. Apply to original file
python .claude/skills/epub-translator/scripts/batch_translator.py apply \
  "./epub_work/item/xhtml/chapter.xhtml" \
  -t chapter_translated.json
```

### Agent Prompt Template for Parallel Translation

When launching each parallel agent, use this prompt format:

```
Translate the chunk file: chunks/chunk_XXX.json

Instructions:
1. Read the file chunks/chunk_XXX.json
2. For each paragraph, translate the 'jp' field to Traditional Chinese and put it in 'tr'
3. Use the glossary provided in the file for consistent terminology
4. Save the result to chunks/chunk_XXX_translated.json

IMPORTANT:
- Only modify the chunk file assigned to you
- Do NOT write to any other files
- Do NOT modify the original XHTML files
```

### Available Scripts

| Script | Purpose |
|--------|---------|
| `split_for_parallel.py` | Split XHTML into chunks for parallel agents |
| `merge_parallel.py` | Merge translated chunks back together |
| `merge_parallel.py --status` | Check translation progress |
| `batch_translator.py apply` | Apply merged translations to XHTML |

---

## Translation Workflow

When the user asks to translate a Japanese EPUB, follow these steps:

### Phase 1: Setup & Analysis

1. **Verify dependencies are installed**:
   ```bash
   python -c "import bs4; import lxml; print('Dependencies OK')"
   ```
   If missing, install with: `pip install beautifulsoup4 lxml`

2. **Analyze the EPUB structure**:
   ```bash
   python .claude/skills/epub-translator/scripts/epub_extractor.py --analyze "path/to/book.epub"
   ```
   This shows: file count, total text volume, chapter structure, metadata

### Phase 2: Extraction

3. **Extract EPUB to working directory**:
   ```bash
   python .claude/skills/epub-translator/scripts/epub_extractor.py "path/to/book.epub" --output-dir ./epub_work
   ```
   This creates:
   - `./epub_work/` - extracted EPUB contents
   - `./epub_work/manifest.json` - translation progress tracker

### Phase 3: Glossary Creation (IMPORTANT for consistency)

4. **Extract glossary candidates** (character names, places, terms):
   ```bash
   python .claude/skills/epub-translator/scripts/glossary_extractor.py ./epub_work --output glossary.json
   ```

5. **Review and fill in glossary translations**:
   - Open `glossary.json`
   - Claude translates character names, place names, and key terms
   - This ensures consistent translations throughout the book
   - Save the completed glossary

### Phase 4: Batch Translation

6. **For each XHTML file, translate using batch workflow**:

   **For small files (<100 paragraphs):**
   ```bash
   # Extract all paragraphs with glossary
   python .claude/skills/epub-translator/scripts/batch_translator.py extract \
     "./epub_work/OEBPS/chapter1.xhtml" \
     -g glossary.json \
     -o ch1_batch.json

   # Claude translates all paragraphs in the JSON (modify 'tr' fields)

   # Apply all translations at once
   python .claude/skills/epub-translator/scripts/batch_translator.py apply \
     "./epub_work/OEBPS/chapter1.xhtml" \
     -t ch1_translated.json
   ```

   **For large files (>100 paragraphs):**
   ```bash
   # Create chunked template (50 paragraphs per chunk)
   python .claude/skills/epub-translator/scripts/batch_translator.py template \
     "./epub_work/OEBPS/large_chapter.xhtml" \
     --chunk-size 50 \
     -g glossary.json \
     -o chapter_template.json

   # Translate each chunk, then merge
   python .claude/skills/epub-translator/scripts/batch_translator.py merge \
     chapter_template.json chunk1.json chunk2.json \
     -o all_translations.json

   # Apply merged translations
   python .claude/skills/epub-translator/scripts/batch_translator.py apply \
     "./epub_work/OEBPS/large_chapter.xhtml" \
     -t all_translations.json
   ```

   **For very small files (<50 paragraphs) - Inline mode (fastest):**
   ```bash
   # Output clean HTML (ruby removed)
   python .claude/skills/epub-translator/scripts/batch_translator.py inline \
     "./epub_work/OEBPS/chapter.xhtml" -o chapter_clean.html

   # Claude reads the HTML, translates all text in-place,
   # then uses Write tool to save the translated HTML directly
   ```

### Phase 5: Metadata & Assembly

7. **Update metadata**:
   - Edit the OPF file to change `<dc:language>` to target language
   - Optionally translate `<dc:title>` and other metadata

8. **Assemble final EPUB**:
   ```bash
   python .claude/skills/epub-translator/scripts/epub_assembler.py ./epub_work --output "translated_book.epub"
   ```

9. **Validate** (optional but recommended):
   ```bash
   python .claude/skills/epub-translator/scripts/epub_assembler.py ./epub_work --validate-only
   ```

## Context Management

The batch translation workflow handles context automatically:

1. **Glossary Integration**: Character names, places, and terms are consistently used via the glossary file
2. **Chunk Context**: When using chunked templates for large files, the last 3 paragraphs of each chunk are included as context for the next chunk
3. **Manual Context**: For narrative continuity across chapters, you can track important plot points or character developments in notes between files

## Multi-Volume Series Translation

For book series, maintain consistency across volumes by:

1. **Preserving the glossary**: After completing Volume 1, save the complete glossary with all character names, places, and terms
2. **Starting Volume 2 with Volume 1 glossary**: Use the same glossary file for Volume 2 to maintain naming consistency
3. **Adding new entries**: When new characters or terms appear in later volumes, add them to the existing glossary
4. **Story notes**: Keep notes about major plot points between volumes for narrative continuity


## Configuration

### Default Settings
- **Target Language**: Traditional Chinese (`zh-Hant`)
- **Ruby/Furigana Handling**: Remove entirely, keep only base text
- **Honorifics**: Preserve in romanized form (e.g., -san, -kun)

### Customization
Users can specify different preferences:
- Target language (e.g., `en` for English, `zh-Hans` for Simplified Chinese)
- Ruby handling (remove, keep, or convert to parenthetical)
- Honorific handling (preserve, translate, or remove)

## Reference Documents

- **EPUB_FORMAT.md**: EPUB 3.0 structure and format reference
- **TRANSLATION_GUIDE.md**: Japanese-specific translation guidelines

## Progress Tracking

The `manifest.json` file tracks translation progress:

```json
{
  "source_epub": "book.epub",
  "target_language": "zh-Hant",
  "files": {
    "OEBPS/chapter1.xhtml": {
      "status": "completed",
      "segments": 150,
      "translated": 150
    },
    "OEBPS/chapter2.xhtml": {
      "status": "pending",
      "segments": 200,
      "translated": 0
    }
  }
}
```

This allows resuming translation if interrupted.

## Troubleshooting

### Common Issues

1. **Missing dependencies**: Run `pip install beautifulsoup4 lxml`
2. **Invalid EPUB**: Ensure the source file is a valid EPUB (ZIP with specific structure)
3. **Encoding issues**: The scripts handle UTF-8; report if other encodings are needed
4. **Large files**: Use `batch_translator.py template` to create chunked translations for files with many paragraphs

### Validation Errors

If assembly fails validation:
1. Check that all required files exist in the work directory
2. Ensure OPF file has valid XML syntax
3. Verify mimetype file contains exactly "application/epub+zip"
