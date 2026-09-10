---
name: epub-translator
description: Translate a Japanese novel in EPUB format to Traditional Chinese, preserving formatting, structure and styling
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Agent
---

# Japanese EPUB translator

Translates a Japanese novel to Traditional Chinese while keeping the EPUB's
markup, CSS, images and reading order intact.

One subagent reads the whole book into a single context, then translates it
chapter by chapter. There is no chunking and no parallelism: a volume is roughly
123K tokens of source and 85K of output, about a fifth of a 1M context window,
so sharding buys nothing and costs consistency.

## Setup

```bash
pip install beautifulsoup4 lxml
```

## Pipeline

```bash
# 1. Unpack. Writes work/source (never modified), work/build, chapter sources,
#    and work/ruby_index.json.
python scripts/run.py extract "book.epub"

# 2. Translate. Launch the jp-zhtw subagent (see below).

# 3. Validate.
python scripts/run.py qa

# 4. Repair anything that failed, then re-run qa.
python scripts/run.py fix -c ch05
#    Hand work/chapters/ch05.fix.md back to the subagent; merge its reply into
#    work/chapters/ch05.tsv, then: python scripts/run.py qa -c ch05

# 5. Write translations into work/build.
python scripts/run.py apply

# 6. Translate the package metadata. The renderings come from the agent - it
#    settled the author's name in work/glossary.json while reading the book.
python scripts/run.py metadata --title "..." --creator "..." --lang zh-TW

# 7. Repackage.
python scripts/run.py assemble -o "translated.epub"

# Progress at any point:
python scripts/run.py status
```

## Launching the translator

After `extract`, launch the `jp-zhtw` agent with the Agent tool:

```
Translate the book in work/. Follow your agent instructions: read every
work/chapters/*.src.tsv and work/ruby_index.json first, write work/style.md,
work/glossary.json and work/bible.md, then translate chapter by chapter,
writing work/chapters/chNN.tsv after each one.
```

The agent definition is `.claude/agents/jp-zhtw.md`. Do not pass a model
override — the tier is fixed there deliberately.

For a revision round, send it the contents of `work/chapters/chNN.fix.md` and
merge the `id<TAB>text` lines it returns into that chapter's `.tsv`.

## Work directory

```
work/
  source/     pristine extraction - never a write target
  build/      seeded from source; the only write target
  chapters/   chNN.src.tsv (source), chNN.tsv (translation),
              chNN.qa.json (report), chNN.fix.md (revision request)
  state/      progress.json
  style.md  bible.md  glossary.json  ruby_index.json
```

`apply` always reads `source/` and writes `build/`, and refuses to write over its
own input, so every step is re-runnable and a dead run resumes from `status`.

## What QA checks

`run.py qa` reports, per chapter: kana left untranslated, Simplified characters,
Japanese shinjitai forms, dropped character and place names, length ratios
outside the range real translations occupy, markup or JSON leaking into the
prose, degenerate repetition, and punctuation problems. Thresholds are
calibrated against 2683 paragraphs of real output, so a clean chapter really is
quiet — on that corpus the whole validator reports two findings, both genuine.

Exit codes: `0` clean, `1` warnings only, `2` errors, `3` structural failure.

Punctuation warnings are fixable without a model: `qa_check.py <stem> --fix-punct`.

**A clean report does not mean the translation is good.** No mechanical check
can see whether 僕 and 俺 still sound like different people, whether a joke
survived, or whether the register held. That is why the model tier in the agent
definition is set where it is.

## Multi-volume series

Carry `work/glossary.json`, `work/style.md` and `work/bible.md` from the finished
volume into the next one's `work/` before launching the agent. It will extend
them rather than invent new renderings for names you have already settled.

## Scripts

| Script | Purpose |
|--------|---------|
| `run.py` | The pipeline: `extract`, `status`, `qa`, `fix`, `apply`, `metadata`, `assemble` |
| `epub_text.py` | The single traversal both extraction and application use |
| `batch_translator.py` | `extract` / `apply` for one XHTML file |
| `qa_check.py` | Validate one chapter |
| `ruby_index.py` | Index furigana readings the translator would otherwise never see |
| `metadata_translator.py` | OPF title/author/language (driven by `run.py metadata`) |
| `epub_assembler.py` | Standalone EPUB validation |
| `epub_extractor.py` | Size and structure report for a book, before you start |
| `tools/gen_charsets.py` | Regenerate `data/*.txt` from OpenCC (dev only) |

## Tests

```bash
python tests/test_roundtrip.py    # paragraph placement, TSV codec, idempotence
python tests/test_qa_check.py     # every check, and silence on real prose
```

Both use the sample book in `../epub-translator_backup/` when it is present and
skip those cases when it is not.

## Reference

- `EPUB_FORMAT.md` — EPUB 3.0 structure
- `TRANSLATION_GUIDE.md` — Japanese translation guidance

## Troubleshooting

- **`refusing to overwrite the source file`** — `apply` never writes into
  `source/`. Pass a path under `build/`. This is the guard against the pipeline
  destroying its own input.
- **`N paragraph(s) had no translation`** — the `.tsv` is missing ids. Check
  `run.py status`, then re-translate the chapter.
- **`translation id(s) not present in the source`** — the `.tsv` has ids the
  chapter does not contain, usually a merge that crossed chapters.
- **QA reports Simplified characters everywhere** — `data/simp_only.txt` is
  missing or stale. Regenerate with `tools/gen_charsets.py`.
